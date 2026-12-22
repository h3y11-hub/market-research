# core/multi_backtester.py
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from core.backtester import BacktestResult


@dataclass(frozen=True)
class MultiBacktestOutput:
    """Wraps standard BacktestResult (for core.plots / core.metrics) with multi-stock stats."""
    result: BacktestResult
    weights_history: pd.DataFrame          # end-of-day drifted weights (dates x tickers)
    avg_capital_utilization: float         # mean sum(|w_i,t|) across all days
    time_in_market: float                  # % of days with >= 1 open position
    trades: int                            # individual stock round-trips
    trade_win_rate: float
    avg_trade_return: float
    skipped_trade_attempts: int            # blocked due to NaN/missing Open[t]


def run_multi_backtest(
    open_df: pd.DataFrame,
    close_df: pd.DataFrame,
    active_mask: pd.DataFrame,
    benchmark_close: pd.Series,
    slot_weight: float = 0.10,
    cost_bps_per_side: float = 2.0,
    benchmark_label: str = "SPY B&H",
) -> MultiBacktestOutput:
    """
    Self-financing, long-only, next-open multi-asset backtester.

    active_mask[t, ticker] == True means target holding decided at Close[t].
    Execution happens at Open[t+1].
    Positions float passively between entry and exit (no daily trim churn).
    Cash earns 0%.
    """
    if not open_df.index.equals(close_df.index) or not open_df.index.equals(active_mask.index):
        raise ValueError("open_df, close_df, and active_mask must share the exact same index.")
    if not open_df.index.is_monotonic_increasing:
        raise ValueError("Price index must be sorted ascending.")
    if not list(open_df.columns) == list(close_df.columns) == list(active_mask.columns):
        raise ValueError("Columns (tickers) must match across open_df, close_df, and active_mask.")

    dates = open_df.index
    tickers = list(open_df.columns)
    n_days, n_assets = len(dates), len(tickers)
    cost_rate = cost_bps_per_side / 10_000.0

    # Forward-fill close strictly for mark-to-market continuity; keep raw Open for tradability checks
    close_ff = close_df.astype(float).ffill().to_numpy()
    open_arr = open_df.astype(float).to_numpy()
    sig_arr = active_mask.fillna(False).to_numpy(dtype=bool)

    gross_ret = np.zeros(n_days, dtype=float)
    net_ret = np.zeros(n_days, dtype=float)
    turnover_arr = np.zeros(n_days, dtype=float)
    weights_hist = np.zeros((n_days, n_assets), dtype=float)
    gross_exp = np.zeros(n_days, dtype=float)

    # Track per-stock round-trip net returns (approximate per-slot compounded return incl. fees)
    cur_w = np.zeros(n_assets, dtype=float)
    open_trade_mult = np.ones(n_assets, dtype=float)
    is_holding = np.zeros(n_assets, dtype=bool)
    completed_trades: list[float] = []
    skipped_attempts = 0

    for t in range(1, n_days):
        prev_close = close_ff[t - 1]
        o_t = open_arr[t]
        c_t = close_ff[t]

        tradable_open = np.isfinite(o_t) & (o_t > 0.0) & np.isfinite(prev_close) & (prev_close > 0.0)

        # 1. Overnight move: Close[t-1] -> Open[t] on carried weights
        r_on = np.zeros(n_assets, dtype=float)
        r_on[tradable_open] = (o_t[tradable_open] / prev_close[tradable_open]) - 1.0

        port_r_on = float(np.dot(cur_w, r_on))
        eq_on = 1.0 + port_r_on
        if eq_on <= 0.0:
            w_pre = np.zeros(n_assets, dtype=float)
            eq_on = 0.0
        else:
            w_pre = (cur_w * (1.0 + r_on)) / eq_on

        # Compound overnight return on existing trades
        for j in range(n_assets):
            if is_holding[j]:
                open_trade_mult[j] *= (1.0 + r_on[j])

        # 2. Execution at Open[t] using signal frozen at Close[t-1]
        sig_prev = sig_arr[t - 1]
        w_tgt = w_pre.copy()

        # Process sells FIRST so freed cash funds new buys without phantom leverage
        want_sell = (~sig_prev) & is_holding
        can_sell = want_sell & tradable_open
        skipped_attempts += int((want_sell & ~tradable_open).sum())
        w_tgt[can_sell] = 0.0

        # Process buys (also retries any previously blocked entry whose signal is still True)
        want_buy = sig_prev & (~is_holding)
        can_buy = want_buy & tradable_open
        skipped_attempts += int((want_buy & ~tradable_open).sum())

        n_buy = int(can_buy.sum())
        if n_buy > 0:
            desired_buy = np.zeros(n_assets, dtype=float)
            desired_buy[can_buy] = slot_weight
            cash_avail = max(0.0, 1.0 - float(w_tgt.sum()))
            total_buy = float(desired_buy.sum())
            if total_buy > cash_avail and total_buy > 0.0:
                desired_buy *= (cash_avail / total_buy)
            w_tgt[can_buy] = desired_buy[can_buy]

        # Turnover & execution costs
        delta_w = np.abs(w_tgt - w_pre)
        turn_t = float(delta_w.sum())
        turnover_arr[t] = turn_t

        # Update round-trip trade ledger at Open[t]
        for j in range(n_assets):
            if can_sell[j]:
                completed_trades.append(open_trade_mult[j] * (1.0 - cost_rate) - 1.0)
                open_trade_mult[j] = 1.0
                is_holding[j] = False
            elif can_buy[j] and w_tgt[j] > 0.0:
                open_trade_mult[j] = 1.0 - cost_rate
                is_holding[j] = True

        # 3. Intraday move: Open[t] -> Close[t] on post-trade weights
        valid_id = np.isfinite(o_t) & (o_t > 0.0) & np.isfinite(c_t) & (c_t > 0.0)
        r_id = np.zeros(n_assets, dtype=float)
        r_id[valid_id] = (c_t[valid_id] / o_t[valid_id]) - 1.0

        port_r_id = float(np.dot(w_tgt, r_id))
        gross_ret[t] = eq_on * (1.0 + port_r_id) - 1.0
        net_ret[t] = eq_on * (1.0 - turn_t * cost_rate) * (1.0 + port_r_id) - 1.0

        for j in range(n_assets):
            if is_holding[j]:
                open_trade_mult[j] *= (1.0 + r_id[j])

        # Drift weights to end of day Close[t]
        eq_id = 1.0 + port_r_id
        cur_w = (w_tgt * (1.0 + r_id)) / eq_id if eq_id > 0.0 else np.zeros(n_assets, dtype=float)
        weights_hist[t] = cur_w
        gross_exp[t] = float(w_tgt.sum())

    # Benchmark aligned to evaluation index
    bench_aligned = benchmark_close.reindex(dates).astype(float).ffill()
    bench_ret = bench_aligned.div(bench_aligned.shift(1)).sub(1.0).fillna(0.0)

    gross_s = pd.Series(gross_ret, index=dates, name="Gross")
    net_s = pd.Series(net_ret, index=dates, name="Net")
    turn_s = pd.Series(turnover_arr, index=dates, name="Turnover")
    exp_s = pd.Series(gross_exp, index=dates, name="GrossExposure")
    prev_exp_s = exp_s.shift(1).fillna(0.0)

    result = BacktestResult(
        gross_returns=gross_s,
        net_returns=net_s,
        benchmark_returns=bench_ret.rename(benchmark_label),
        gross_equity=(1.0 + gross_s).cumprod().rename("Gross"),
        net_equity=(1.0 + net_s).cumprod().rename("Net"),
        benchmark_equity=(1.0 + bench_ret).cumprod().rename(benchmark_label),
        new_weights=exp_s,
        prev_weights=prev_exp_s,
        turnover=turn_s,
        cost_bps_per_side=cost_bps_per_side,
        execution="next_open",
        benchmark_label=benchmark_label,
    )

    trades_arr = np.asarray(completed_trades, dtype=float)
    return MultiBacktestOutput(
        result=result,
        weights_history=pd.DataFrame(weights_hist, index=dates, columns=tickers),
        avg_capital_utilization=float(exp_s.mean()),
        time_in_market=float((exp_s > 0.0).mean()),
        trades=len(completed_trades),
        trade_win_rate=float((trades_arr > 0.0).mean()) if len(trades_arr) > 0 else float("nan"),
        avg_trade_return=float(trades_arr.mean()) if len(trades_arr) > 0 else float("nan"),
        skipped_trade_attempts=skipped_attempts,
    )
