from __future__ import annotations

import numpy as np
import pandas as pd

from core.backtester import BacktestResult


def _series_stats(
    returns: pd.Series,
    equity: pd.Series,
    rf_annual: float = 0.0,
    trading_days: int = 252,
    new_w: pd.Series | None = None,
    prev_w: pd.Series | None = None,
    turnover: pd.Series | None = None,
) -> dict[str, float]:
    r = returns.dropna()
    n_days = len(r)
    if n_days < 2 or equity.iloc[-1] <= 0:
        return {}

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
        "Exposure": np.nan,
        "Ann. Turnover": np.nan,
        "Trades": np.nan,
        "Trade Win Rate": np.nan,
        "Avg Trade Return": np.nan,
    }

    if new_w is not None and prev_w is not None and turnover is not None:
        stats["Exposure"] = float((new_w != 0).mean())
        stats["Ann. Turnover"] = float(turnover.mean() * trading_days)

        # Round-trip trade grouping (exact for long/flat or short/flat;
        # approximate if flipping directly from +1 to -1 without passing through 0).
        in_trade = (prev_w != 0) | (new_w != 0)
        is_entry = (new_w != 0) & (new_w != prev_w)
        trade_id = is_entry.cumsum()

        if in_trade.any():
            trade_rets = (
                returns.loc[in_trade]
                .groupby(trade_id.loc[in_trade])
                .apply(lambda s: float((1.0 + s).prod() - 1.0))
            )
            stats["Trades"] = float(len(trade_rets))
            stats["Trade Win Rate"] = float((trade_rets > 0).mean())
            stats["Avg Trade Return"] = float(trade_rets.mean())
        else:
            stats["Trades"] = 0.0

    return stats


def compute_metrics(
    result: BacktestResult,
    rf_annual: float = 0.0,
    trading_days: int = 252,
) -> pd.DataFrame:
    """Returns a comparison DataFrame with columns: Gross, Net, Benchmark."""
    gross = _series_stats(
        result.gross_returns, result.gross_equity, rf_annual, trading_days,
        result.new_weights, result.prev_weights, result.turnover,
    )
    net = _series_stats(
        result.net_returns, result.net_equity, rf_annual, trading_days,
        result.new_weights, result.prev_weights, result.turnover,
    )
    bench = _series_stats(
        result.benchmark_returns, result.benchmark_equity, rf_annual, trading_days
    )
    return pd.DataFrame({"Gross": gross, "Net": net, result.benchmark_label: bench})


def format_markdown_table(metrics_df: pd.DataFrame) -> str:
    """Formats compute_metrics() output as a GitHub-ready Markdown table."""
    pct_rows = {
        "Total Return", "CAGR", "Ann. Volatility",
        "Max Drawdown", "Exposure", "Trade Win Rate", "Avg Trade Return",
    }
    cols = list(metrics_df.columns)
    lines = [
        "| Metric | " + " | ".join(cols) + " |",
        "| --- | " + " | ".join(["---:"] * len(cols)) + " |",
    ]
    for metric, row in metrics_df.iterrows():
        formatted = []
        for val in row:
            if pd.isna(val):
                formatted.append("—")
            elif metric == "Trades":
                formatted.append(f"{int(val)}")
            elif metric == "Ann. Turnover":
                formatted.append(f"{val:.2f}x")
            elif metric in pct_rows:
                formatted.append(f"{val * 100:.2f}%")
            else:
                formatted.append(f"{val:.2f}")
        lines.append(f"| {metric} | " + " | ".join(formatted) + " |")
    return "\n".join(lines)
