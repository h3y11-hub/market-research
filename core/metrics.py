# core/metrics.py
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from core.backtester import BacktestResult
    from core.multi_backtester import MultiBacktestOutput


def _infer_single_asset_trades(
    returns: pd.Series,
    new_w: pd.Series,
    prev_w: pd.Series,
) -> tuple[float, float, float]:
    """Round-trip trade stats for single-asset (long/flat or short/flat) backtests."""
    in_trade = (prev_w != 0) | (new_w != 0)
    if not in_trade.any():
        return 0.0, np.nan, np.nan

    is_entry = (new_w != 0) & (new_w != prev_w)
    trade_id = is_entry.cumsum()
    trade_rets = (
        returns.loc[in_trade]
        .groupby(trade_id.loc[in_trade])
        .apply(lambda s: float((1.0 + s).prod() - 1.0))
    )
    return (
        float(len(trade_rets)),
        float((trade_rets > 0).mean()),
        float(trade_rets.mean()),
    )


def _series_stats(
    returns: pd.Series,
    rf_annual: float = 0.0,
    trading_days: int = 252,
    new_w: pd.Series | None = None,
    turnover: pd.Series | None = None,
    trade_stats: tuple[float, float, float] | None = None,
) -> dict[str, float]:
    r = returns.dropna()
    if len(r) < 2:
        return {}

    equity = (1.0 + r).cumprod()
    if equity.iloc[-1] <= 0:
        return {}

    n_days = len(r)
    total_ret = float(equity.iloc[-1] - 1.0)
    cagr = float(equity.iloc[-1] ** (trading_days / n_days) - 1.0)
    ann_vol = float(r.std(ddof=1) * np.sqrt(trading_days))

    excess = r - (rf_annual / trading_days)
    ex_std = excess.std(ddof=1)
    sharpe = float((excess.mean() / ex_std) * np.sqrt(trading_days)) if ex_std > 0 else 0.0

    downside_dev = float(np.sqrt(np.mean(np.minimum(excess, 0.0) ** 2)) * np.sqrt(trading_days))
    sortino = float((excess.mean() * trading_days) / downside_dev) if downside_dev > 0 else np.nan

    drawdown = equity.div(equity.cummax()).sub(1.0)
    max_dd = float(drawdown.min())
    calmar = float(cagr / abs(max_dd)) if max_dd < 0 else np.nan

    stats: dict[str, float] = {
        "Total Return": total_ret,
        "CAGR": cagr,
        "Ann. Volatility": ann_vol,
        "Sharpe Ratio": sharpe,
        "Sortino Ratio": sortino,
        "Max Drawdown": max_dd,
        "Calmar Ratio": calmar,
        "Time-in-Market": float((new_w.abs() > 0).mean()) if new_w is not None else np.nan,
        "Avg Capital Util": float(new_w.abs().mean()) if new_w is not None else np.nan,
        "Ann. Turnover": float(turnover.mean() * trading_days) if turnover is not None else np.nan,
        "Trades": np.nan,
        "Trade Win Rate": np.nan,
        "Avg Trade Return": np.nan,
    }

    if trade_stats is not None:
        stats["Trades"], stats["Trade Win Rate"], stats["Avg Trade Return"] = trade_stats

    return stats


def compute_metrics(
    output: BacktestResult | MultiBacktestOutput,
    rf_annual: float = 0.0,
    trading_days: int = 252,
    start: str | None = None,
    end: str | None = None,
    extra_benchmarks: dict[str, pd.Series] | None = None,
) -> pd.DataFrame:
    """
    Unified metrics table for both BacktestResult (single-asset) and MultiBacktestOutput.
    extra_benchmarks maps display labels to CLOSE price Series (aligned before slicing).
    """
    is_multi = hasattr(output, "result")
    res: Any = output.result if is_multi else output
    is_full_window = (start is None) and (end is None)

    gross_r = res.gross_returns.loc[start:end]
    net_r = res.net_returns.loc[start:end]
    bench_r = res.benchmark_returns.loc[start:end]
    new_w = res.new_weights.loc[start:end]
    prev_w = res.prev_weights.loc[start:end]
    turnover = res.turnover.loc[start:end]

    if is_multi:
        # MultiBacktestOutput tracks net round-trip stats across the full run only
        if is_full_window:
            gross_trades = (float(output.trades), np.nan, np.nan)
            net_trades = (
                float(output.trades),
                float(output.trade_win_rate),
                float(output.avg_trade_return),
            )
        else:
            gross_trades = None
            net_trades = None
    else:
        gross_trades = _infer_single_asset_trades(gross_r, new_w, prev_w)
        net_trades = _infer_single_asset_trades(net_r, new_w, prev_w)

    columns: dict[str, dict[str, float]] = {
        "Gross": _series_stats(gross_r, rf_annual, trading_days, new_w, turnover, gross_trades),
        "Net": _series_stats(net_r, rf_annual, trading_days, new_w, turnover, net_trades),
        res.benchmark_label: _series_stats(bench_r, rf_annual, trading_days),
    }

    if extra_benchmarks:
        full_idx = res.net_returns.index
        for label, close_s in extra_benchmarks.items():
            if label in columns:
                continue
            aligned = close_s.reindex(full_idx).astype(float).ffill()
            # Compute returns before slicing so day-1 of a sub-period isn't zeroed out
            r_full = aligned.div(aligned.shift(1)).sub(1.0).fillna(0.0)
            columns[label] = _series_stats(r_full.loc[start:end], rf_annual, trading_days)

    df = pd.DataFrame(columns)
    df.attrs["net_bps"] = res.cost_bps_per_side
    return df


def format_rows_table(rows: list[dict[str, str]], markdown: bool = False) -> str:
    """Renders any list of equal-key dicts as an aligned console or Markdown table."""
    if not rows:
        return ""
    cols = list(rows[0].keys())
    widths = [max(len(c), *(len(str(r[c])) for r in rows)) for c in cols]

    def fmt_row(values: list[str]) -> str:
        padded = [
            f"{v:<{w}}" if i == 0 else f"{v:>{w}}"
            for i, (v, w) in enumerate(zip(values, widths))
        ]
        if markdown:
            return "| " + " | ".join(padded) + " |"
        return "  ".join(padded)

    lines = [fmt_row(cols)]
    if markdown:
        sep = [
            "-" * w if i == 0 else "-" * max(w - 1, 1) + ":"
            for i, w in enumerate(widths)
        ]
        lines.append("| " + " | ".join(sep) + " |")
    else:
        lines.append("  ".join("-" * w for w in widths))

    for r in rows:
        lines.append(fmt_row([str(r[c]) for c in cols]))
    return "\n".join(lines)


def format_table(
    metrics_df: pd.DataFrame,
    net_bps: float | None = None,
    markdown: bool = False,
) -> str:
    """Formats compute_metrics() output with automatic Net (X.X bps) column labeling."""
    pct_rows = {
        "Total Return", "CAGR", "Ann. Volatility", "Max Drawdown",
        "Time-in-Market", "Avg Capital Util", "Trade Win Rate", "Avg Trade Return",
    }
    bps = metrics_df.attrs.get("net_bps") if net_bps is None else net_bps
    raw_cols = list(metrics_df.columns)
    display_cols = [
        f"Net ({bps:.1f} bps)" if (c == "Net" and bps is not None) else c
        for c in raw_cols
    ]

    rows: list[dict[str, str]] = []
    for metric, row in metrics_df.iterrows():
        entry: dict[str, str] = {"Metric": str(metric)}
        for raw_c, disp_c in zip(raw_cols, display_cols):
            val = row[raw_c]
            if pd.isna(val):
                entry[disp_c] = "—"
            elif metric == "Trades":
                entry[disp_c] = f"{int(val)}"
            elif metric == "Ann. Turnover":
                entry[disp_c] = f"{val:.2f}x"
            elif metric in pct_rows:
                entry[disp_c] = f"{val * 100:.2f}%"
            else:
                entry[disp_c] = f"{val:.2f}"
        rows.append(entry)

    return format_rows_table(rows, markdown=markdown)


def format_markdown_table(metrics_df: pd.DataFrame, net_bps: float | None = None) -> str:
    """Backwards-compatible padded Markdown wrapper."""
    return format_table(metrics_df, net_bps=net_bps, markdown=True)
