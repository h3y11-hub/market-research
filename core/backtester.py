from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import pandas as pd


@dataclass(frozen=True)
class BacktestResult:
    """Standard container passed from backtester -> metrics & plots."""
    gross_returns: pd.Series
    net_returns: pd.Series
    benchmark_returns: pd.Series
    gross_equity: pd.Series
    net_equity: pd.Series
    benchmark_equity: pd.Series
    new_weights: pd.Series
    prev_weights: pd.Series
    turnover: pd.Series
    cost_bps_per_side: float
    execution: str
    benchmark_label: str


def run_backtest(
    df: pd.DataFrame,
    target_weights: pd.Series,
    cost_bps_per_side: float = 2.0,
    execution: Literal["next_open", "close"] = "next_open",
    benchmark_label: str = "Buy & Hold",
) -> BacktestResult:
    """
    Single-asset vectorized backtester.

    Assumes target_weights[t] is decided using information available at Close[t].
    - execution="next_open": trades at Open[t+1], earning Close[t]->Open[t+1] on old weight
      and Open[t+1]->Close[t+1] on new weight.
    - execution="close": trades at Close[t] auction, earning Close[t]->Close[t+1] on new weight.

    Note: Cash earns 0%. Short borrow fees and margin financing are not modeled here.
    """
    required_cols = {"Open", "Close"}
    if not required_cols.issubset(df.columns):
        raise ValueError(f"df must contain columns {required_cols}, got {set(df.columns)}")
    if not df.index.is_monotonic_increasing:
        raise ValueError("df.index must be sorted chronologically (ascending).")
    if not df.index.equals(target_weights.index):
        raise ValueError("target_weights.index must match df.index exactly.")
    if execution not in {"next_open", "close"}:
        raise ValueError(f"Unknown execution mode: {execution}")

    open_px = df["Open"].astype(float)
    close_px = df["Close"].astype(float)
    w = target_weights.astype(float).fillna(0.0)
    cost_rate = cost_bps_per_side / 10_000.0

    # Benchmark: Buy & Hold Close-to-Close
    bench_ret = close_px.div(close_px.shift(1)).sub(1.0).fillna(0.0)

    if execution == "next_open":
        r_on = open_px.div(close_px.shift(1)).sub(1.0).fillna(0.0)
        r_id = close_px.div(open_px).sub(1.0).fillna(0.0)

        new_w = w.shift(1).fillna(0.0)   # decided Close[t-1], filled Open[t]
        prev_w = w.shift(2).fillna(0.0)  # held overnight Close[t-1] -> Open[t]
        turnover = (new_w - prev_w).abs()

        gross_ret = (1.0 + prev_w * r_on) * (1.0 + new_w * r_id) - 1.0
        net_ret = (
            (1.0 + prev_w * r_on)
            * (1.0 - turnover * cost_rate)
            * (1.0 + new_w * r_id)
            - 1.0
        )
    else:  # execution == "close"
        new_w = w.shift(1).fillna(0.0)   # decided & filled Close[t-1], held Close[t-1]->Close[t]
        prev_w = w.shift(2).fillna(0.0)
        turnover = (new_w - prev_w).abs()

        gross_ret = new_w * bench_ret
        net_ret = (1.0 + gross_ret) * (1.0 - turnover * cost_rate) - 1.0

    return BacktestResult(
        gross_returns=gross_ret.rename("Gross"),
        net_returns=net_ret.rename("Net"),
        benchmark_returns=bench_ret.rename(benchmark_label),
        gross_equity=(1.0 + gross_ret).cumprod().rename("Gross"),
        net_equity=(1.0 + net_ret).cumprod().rename("Net"),
        benchmark_equity=(1.0 + bench_ret).cumprod().rename(benchmark_label),
        new_weights=new_w,
        prev_weights=prev_w,
        turnover=turnover,
        cost_bps_per_side=cost_bps_per_side,
        execution=execution,
        benchmark_label=benchmark_label,
    )
