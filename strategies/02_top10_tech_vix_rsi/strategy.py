# Buy when the VIX/VIX3M is above 1.05 AND the RSI(14) >= 40
# Exit when VIX/VIX3M < 0.90 at close
from __future__ import annotations

import sys
import urllib.request
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.metrics import compute_metrics, format_rows_table, format_table
from core.multi_backtester import MultiBacktestOutput, run_multi_backtest
from core.plots import plot_backtest

# ------------------------------------------------------------------
# CONFIG
# ------------------------------------------------------------------
SIGNAL_MODE: Literal["vix_ratio", "pcr_csv"] = "vix_ratio"
PCR_CSV_PATH = ROOT / "data" / "cboe_total_pcr.csv"

TOP10_TECH_2024 = [
    "AAPL", "NVDA", "MSFT", "AVGO", "ORCL",
    "CRM", "CSCO", "NOW", "ACN", "IBM",
]

CBOE_VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
CBOE_VIX3M_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX3M_History.csv"


def _fetch_cboe_close(url: str) -> pd.Series:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        df = pd.read_csv(resp, parse_dates=["DATE"])
    df["DATE"] = pd.to_datetime(df["DATE"]).dt.tz_localize(None).dt.normalize()
    df = df.sort_values("DATE").drop_duplicates("DATE", keep="last")
    return df.set_index("DATE")["CLOSE"].astype(float)


def load_fear_signal(mode: str) -> tuple[pd.Series, float, float, str]:
    if mode == "vix_ratio":
        vix = _fetch_cboe_close(CBOE_VIX_URL)
        vix3m = _fetch_cboe_close(CBOE_VIX3M_URL)
        aligned = pd.concat({"vix": vix, "vix3m": vix3m}, axis=1).dropna()
        ratio = aligned["vix"] / aligned["vix3m"].replace(0.0, np.nan)
        return ratio.dropna(), 1.05, 0.90, "VIX/VIX3M"

    if mode == "pcr_csv":
        if not PCR_CSV_PATH.exists():
            raise FileNotFoundError(
                f"Missing {PCR_CSV_PATH}. Either switch SIGNAL_MODE = 'vix_ratio' "
                "or place a Date,PCR CSV of Cboe TOTAL Put/Call Ratio there."
            )
        pcr_df = pd.read_csv(PCR_CSV_PATH)
        pcr_df["Date"] = pd.to_datetime(pcr_df["Date"]).dt.tz_localize(None).dt.normalize()
        pcr_df = pcr_df.sort_values("Date").drop_duplicates("Date", keep="last")
        return pcr_df.set_index("Date")["PCR"].astype(float), 1.20, 0.85, "Total PCR"

    raise ValueError(f"Unknown SIGNAL_MODE: {mode}")


def download_ohlc(tickers: list[str], start: str, end: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = yf.download(
        tickers, start=start, end=end,
        auto_adjust=True, group_by="column", progress=False,
    )
    if raw.empty:
        raise RuntimeError("No price data returned from yfinance.")

    if isinstance(raw.columns, pd.MultiIndex):
        open_df, close_df = raw["Open"].copy(), raw["Close"].copy()
    else:
        t = tickers[0]
        open_df = raw[["Open"]].rename(columns={"Open": t})
        close_df = raw[["Close"]].rename(columns={"Close": t})

    open_df.index = pd.to_datetime(open_df.index).tz_localize(None).normalize()
    close_df.index = pd.to_datetime(close_df.index).tz_localize(None).normalize()
    cols = sorted(set(tickers).intersection(close_df.columns))
    return open_df[cols].sort_index(), close_df[cols].sort_index()


def compute_wilder_rsi(close_df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    delta = close_df.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain.div(avg_loss.replace(0.0, np.nan))
    rsi = 100.0 - (100.0 / (1.0 + rs))
    all_up = (avg_loss == 0.0) & (avg_gain > 0.0)
    flat = (avg_loss == 0.0) & (avg_gain == 0.0)
    rsi = rsi.mask(all_up, 100.0).mask(flat, 50.0)
    return rsi.where(avg_gain.notna())


def generate_active_mask(
    fear_series: pd.Series,
    rsi_df: pd.DataFrame,
    entry_thresh: float,
    exit_thresh: float,
    rsi_max: float = 40.0,
) -> pd.DataFrame:
    """
    Close[t] state machine (filled at Open[t+1] in core.multi_backtester):
    - fear_series[t] < exit_thresh                          -> exit ALL positions.
    - fear_series[t] > entry_thresh AND stock RSI < rsi_max -> enter stock.
    - Otherwise                                             -> hold existing positions.
    """
    dates, tickers = rsi_df.index, list(rsi_df.columns)
    n_days, n_assets = len(dates), len(tickers)

    sig_arr = fear_series.reindex(dates).to_numpy(dtype=float)
    rsi_arr = rsi_df.to_numpy(dtype=float)

    held = np.zeros(n_assets, dtype=bool)
    out = np.zeros((n_days, n_assets), dtype=bool)

    for t in range(n_days):
        val = sig_arr[t]
        if not np.isnan(val):
            if val < exit_thresh:
                held[:] = False
            elif val > entry_thresh:
                for j in range(n_assets):
                    if not held[j] and np.isfinite(rsi_arr[t, j]) and rsi_arr[t, j] < rsi_max:
                        held[j] = True
        out[t] = held

    return pd.DataFrame(out, index=dates, columns=tickers)



def main() -> None:
    warmup_start = "2014-06-01"
    eval_start = "2015-01-01"
    oos_start = "2025-01-01"
    end_date = "2026-12-22"
    cost_bps = 2.0
    rsi_max = 40.0

    fear_s, entry_th, exit_th, sig_label = load_fear_signal(SIGNAL_MODE)
    open_all, close_all = download_ohlc(TOP10_TECH_2024, start=warmup_start, end=end_date)
    _, bench_close_all = download_ohlc(["SPY", "QQQ"], start=warmup_start, end=end_date)

    rsi14_all = compute_wilder_rsi(close_all, period=14)
    active_mask = generate_active_mask(fear_s, rsi14_all, entry_th, exit_th, rsi_max=rsi_max)

    o_eval = open_all.loc[eval_start:]
    c_eval = close_all.loc[eval_start:]
    mask_eval = active_mask.loc[eval_start:]
    spy_eval = bench_close_all["SPY"].loc[eval_start:]
    qqq_eval = bench_close_all["QQQ"].loc[eval_start:]

    # Uses QQQ B&H as primary so columns match Strategy 1 exactly:
    # Gross | Net (2.0 bps) | QQQ B&H | SPY B&H
    # (Swap qqq_eval -> spy_eval and label if you prefer SPY on the PNG chart.)
    mb = run_multi_backtest(
        o_eval, c_eval, mask_eval, qqq_eval,
        slot_weight=0.10, cost_bps_per_side=cost_bps, benchmark_label="QQQ B&H",
    )

    label_b = f"{sig_label} >{entry_th} & RSI<{rsi_max:.0f} / <{exit_th}"

    for title, s_dt, e_dt in [
        ("Full Period (2015–2026)", None, None),
        ("2015–2024 (Hindsight-Biased: 2024 winners)", eval_start, "2024-12-31"),
        ("2025–2026 (True Forward Out-of-Sample)", oos_start, end_date),
    ]:
        print(f"\n{title}")
        m = compute_metrics(mb, rf_annual=0.0, start=s_dt, end=e_dt, extra_benchmarks={"SPY B&H": spy_eval})
        print(format_table(m))

    print(f"\nSkipped trade attempts (missing Open): {mb.skipped_trade_attempts}")

    sweep_rows = []
    for bps in [0.0, 2.0, 5.0, 10.0, 20.0]:
        mb_s = run_multi_backtest(
            o_eval, c_eval, mask_eval, qqq_eval,
            slot_weight=0.10, cost_bps_per_side=bps, benchmark_label="QQQ B&H",
        )
        m = compute_metrics(mb_s, rf_annual=0.0, start=oos_start, end=end_date)["Net"]
        sweep_rows.append({
            "Cost/Side": f"{bps:.1f} bps",
            "CAGR": f"{m['CAGR'] * 100:.2f}%",
            "Sharpe": f"{m['Sharpe Ratio']:.2f}",
            "Max DD": f"{m['Max Drawdown'] * 100:.2f}%",
        })
    print("\nCost Sensitivity (2025–2026 OOS Net):")
    print(format_rows_table(sweep_rows))

    out_png = Path(__file__).parent / "outputs" / "top10_tech_vix_rsi.png"
    plot_backtest(mb.result, f"Top-10 Tech 2024 | {label_b}", out_png)
    print(f"\nSaved chart to: {out_png}")



if __name__ == "__main__":
    main()
