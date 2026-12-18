from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

# Allows running this file directly in PyCharm (note: leading digits block `python -m`).
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.backtester import run_backtest
from core.metrics import compute_metrics, format_markdown_table
from core.plots import plot_backtest


def compute_wilder_rsi(close: pd.Series, period: int = 2) -> pd.Series:
    """Wilder's smoothed RSI."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss > 0, np.where(avg_gain > 0, 100.0, 50.0))
    return rsi.where(avg_gain.notna())


def generate_target_weights(
    df: pd.DataFrame,
    rsi_period: int = 2,
    rsi_entry: float = 10.0,
    trend_ma: int = 200,
    exit_ma: int = 5,
) -> pd.Series:
    """
    Hypothesis: Short-term liquidity selloffs in QQQ during a structural uptrend
    mean-revert within a few sessions.
    - Entry (Close t): Close > SMA(200) AND RSI(2) < 10 -> 100% long
    - Exit  (Close t): Close > SMA(5) -> 0% (cash)
    """
    close = df["Close"].astype(float)
    rsi = compute_wilder_rsi(close, period=rsi_period)
    sma_trend = close.rolling(trend_ma).mean()
    sma_exit = close.rolling(exit_ma).mean()

    entry = (close > sma_trend) & (rsi < rsi_entry)
    exit_ = close > sma_exit

    # Exit takes priority if both fire on the same bar
    raw = np.where(exit_, 0.0, np.where(entry, 1.0, np.nan))
    return pd.Series(raw, index=df.index, name="target_weight").ffill().fillna(0.0)


def main() -> None:
    # Download 1 extra year earlier so SMA(200) is fully warmed up before eval_start
    warmup_start = "2014-01-01"
    eval_start = "2015-01-01"
    end_date = "2026-12-16"

    df = yf.download(
        "QQQ",
        start=warmup_start,
        end=end_date,
        auto_adjust=True,
        multi_level_index=False,
        progress=False,
    )
    if df.empty:
        raise RuntimeError("No QQQ data returned from yfinance.")

    weights = generate_target_weights(df, rsi_period=2, rsi_entry=10.0, trend_ma=200, exit_ma=5)

    # Slice both series to the exact same post-warmup evaluation window
    df_eval = df.loc[eval_start:]
    w_eval = weights.loc[eval_start:]

    # Baseline cost assumption: 2 bps/side (4 bps round-trip).
    # QQQ's NBBO spread averages near 0.00%-0.01%, so 2 bps covers spread + conservative slippage/commissions.
    res = run_backtest(
        df_eval,
        w_eval,
        cost_bps_per_side=2.0,
        execution="next_open",
        benchmark_label="QQQ B&H",
    )

    metrics = compute_metrics(res, rf_annual=0.0)
    print(format_markdown_table(metrics))

    out_png = Path(__file__).parent / "outputs" / "qqq_rsi2_backtest.png"
    plot_backtest(res, title="QQQ RSI(2) Mean Reversion (SMA200 Filter)", save_path=out_png)
    print(f"\nSaved chart to: {out_png}")

    # Bonus: effortless cost-drag sweep by reusing the exact same engine
    print("\nCost Sensitivity (Net Metrics):")
    print("| Cost/Side | CAGR | Sharpe | Max DD |")
    print("| ---: | ---: | ---: | ---: |")
    for bps in [0.0, 2.0, 5.0, 10.0, 20.0]:
        sweep_res = run_backtest(df_eval, w_eval, cost_bps_per_side=bps, execution="next_open")
        m = compute_metrics(sweep_res)["Net"]
        print(f"| {bps:.1f} bps | {m['CAGR']*100:.2f}% | {m['Sharpe Ratio']:.2f} | {m['Max Drawdown']*100:.2f}% |")


if __name__ == "__main__":
    main()
