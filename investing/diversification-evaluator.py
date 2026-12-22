from logging.handlers import DEFAULT_TCP_LOGGING_PORT

import numpy as np
import pandas as pd
import yfinance as yf
from datetime import datetime, timezone
import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "portfolio.db"

def prompt_valid_ticker(existing_tickers: set[str], label: str = "ticker") -> str | None:
    """Prompt for a ticker, verify it exists and has history, or return None to finish."""
    while True:
        raw = input(f"\nEnter {label} (or press Enter / type 'done' to finish): ").strip().upper()
        if raw in ("", "DONE", "Q", "QUIT"):
            return None
        if raw in existing_tickers:
            print(f"  [!] {raw} is already in your portfolio. Enter a different ticker.")
            continue

        print(f"  Checking {raw}...")
        try:
            hist = yf.Ticker(raw).history(period="1y", interval="1d", auto_adjust=True)
            if hist is None or hist.empty or "Close" not in hist or hist["Close"].dropna().shape[0] < 30:
                print(f"  [x] Could not find valid price history for '{raw}'. Check the symbol and try again.")
                continue
            return raw
        except Exception as exc:
            print(f"  [x] Error verifying '{raw}': {exc}")


def prompt_positive_float(prompt_text: str) -> float:
    """Prompt for a positive float (shares or USD allocation)."""
    while True:
        raw = input(prompt_text).strip().replace("$", "").replace(",", "")
        try:
            val = float(raw)
            if val <= 0 or not np.isfinite(val):
                print("  [x] Please enter a positive number.")
                continue
            return val
        except ValueError:
            print("  [x] Invalid number. Try again (e.g., 10 or 500).")


def collect_portfolio() -> dict[str, float]:
    holdings: dict[str, float] = {}
    print("=== Portfolio Input ===")
    while True:
        ticker = prompt_valid_ticker(set(holdings.keys()))
        if ticker is None:
            break
        shares = prompt_positive_float(f"How many shares of {ticker}? ")
        holdings[ticker] = shares
        print(f"  [+] Added {shares:g} shares of {ticker}")
    return holdings


def fetch_closes_usd(tickers: list[str], period: str = "1y") -> pd.DataFrame:
    """Download adjusted closes and convert non-USD tickers to USD when FX pairs exist."""
    unique_tickers = list(dict.fromkeys(t.upper() for t in tickers))
    data = yf.download(
        tickers=unique_tickers,
        period=period,
        interval="1d",
        auto_adjust=True,
        progress=False,
    )
    if data is None or data.empty:
        return pd.DataFrame()

    if isinstance(data.columns, pd.MultiIndex):
        closes = data["Close"] if "Close" in data.columns.get_level_values(0) else data.xs("Close", axis=1, level=-1)
    else:
        closes = data[["Close"]].rename(columns={"Close": unique_tickers[0]})

    closes = closes.reindex(columns=unique_tickers)

    # Best-effort FX normalization for non-USD listings (e.g., .KL -> MYR)
    fx_needed: dict[str, str] = {}
    for t in unique_tickers:
        try:
            info = yf.Ticker(t).fast_info
            curr = (info.get("currency") if isinstance(info, dict) else getattr(info, "currency", None)) or "USD"
            curr = str(curr).upper()
            if curr != "USD" and len(curr) == 3:
                fx_needed[t] = f"USD{curr}=X"
        except Exception:
            pass

    if fx_needed:
        fx_syms = sorted(set(fx_needed.values()))
        fx_data = yf.download(tickers=fx_syms, period=period, interval="1d", auto_adjust=True, progress=False)
        if fx_data is not None and not fx_data.empty:
            if isinstance(fx_data.columns, pd.MultiIndex):
                fx_closes = fx_data["Close"] if "Close" in fx_data.columns.get_level_values(0) else fx_data.xs("Close", axis=1, level=-1)
            else:
                fx_closes = fx_data[["Close"]].rename(columns={"Close": fx_syms[0]})
            for t, fx_sym in fx_needed.items():
                if fx_sym in fx_closes.columns and t in closes.columns:
                    rate = fx_closes[fx_sym].reindex(closes.index).ffill()
                    closes[t] = closes[t] / rate.replace(0, np.nan)

    return closes


def compute_metrics(holdings: dict[str, float], closes_pool: pd.DataFrame, corr_threshold: float = 0.70) -> dict | None:
    tickers = [t for t in holdings.keys() if t in closes_pool.columns]
    if len(tickers) < 2:
        return None

    sub = closes_pool[tickers].copy()
    valid_cols = [c for c in sub.columns if sub[c].dropna().shape[0] >= 30]
    sub = sub[valid_cols].ffill().dropna()
    if sub.shape[1] < 2 or sub.shape[0] < 20:
        return None

    active = list(sub.columns)
    shares = pd.Series({k: holdings[k] for k in active}, dtype=float)
    prices = sub.iloc[-1]
    values = shares * prices
    total_value = float(values.sum())
    weights = (values / total_value).values

    returns = sub.pct_change().dropna()
    trading_days = 252
    cov_ann = returns.cov() * trading_days
    corr_mat = returns.corr()

    n_assets = len(active)
    pair_corrs = []
    high_corr_pairs = []
    for i in range(n_assets):
        for j in range(i + 1, n_assets):
            rho = float(corr_mat.iloc[i, j])
            if np.isfinite(rho):
                pair_corrs.append(rho)
                if rho >= corr_threshold:
                    high_corr_pairs.append((active[i], active[j], rho))
    high_corr_pairs.sort(key=lambda x: x[2], reverse=True)

    vols_ann = np.sqrt(np.diag(cov_ann.values))
    port_var = float(weights.T @ cov_ann.values @ weights)
    port_vol = float(np.sqrt(max(port_var, 0.0)))
    div_ratio = float((weights @ vols_ann) / port_vol) if port_vol > 0 else np.nan
    eff_n_weight = float(1.0 / np.sum(weights ** 2))

    marginal_risk = cov_ann.values @ weights
    risk_contrib = (weights * marginal_risk) / port_var if port_var > 0 else np.zeros_like(weights)
    eff_n_risk = float(1.0 / np.sum(risk_contrib ** 2)) if np.sum(risk_contrib ** 2) > 0 else np.nan

    eigvals = np.linalg.eigvalsh(corr_mat.values)
    pc1_share = float(eigvals[-1] / np.sum(eigvals)) if np.sum(eigvals) > 0 else np.nan

    port_ret = returns.values @ weights
    cum_curve = np.cumprod(1.0 + port_ret)
    peak = np.maximum.accumulate(cum_curve)
    max_dd = float(np.min((cum_curve - peak) / peak))

    q5 = np.percentile(port_ret, 5)
    tail = port_ret[port_ret <= q5]
    cvar_95 = float(np.mean(tail)) if len(tail) > 0 else float(q5)

    return {
        "tickers": active,
        "shares": shares,
        "prices": prices,
        "values": values,
        "total_value": total_value,
        "weights": weights,
        "vols_ann": vols_ann,
        "risk_contrib": risk_contrib,
        "eff_n_weight": eff_n_weight,
        "eff_n_risk": eff_n_risk,
        "avg_corr": float(np.mean(pair_corrs)) if pair_corrs else np.nan,
        "div_ratio": div_ratio,
        "pc1_share": pc1_share,
        "port_vol": port_vol,
        "max_dd": max_dd,
        "cvar_95": cvar_95,
        "high_corr_pairs": high_corr_pairs,
    }

def init_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS holdings (
                portfolio_name TEXT NOT NULL,
                ticker         TEXT NOT NULL,
                shares         REAL NOT NULL,
                updated_at     TEXT NOT NULL,
                PRIMARY KEY (portfolio_name, ticker)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS snapshots (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                portfolio_name   TEXT NOT NULL,
                recorded_at      TEXT NOT NULL,
                period           TEXT NOT NULL,
                total_value_usd  REAL NOT NULL,
                eff_n_weight     REAL,
                eff_n_risk       REAL,
                avg_corr         REAL,
                div_ratio        REAL,
                pc1_share        REAL,
                port_vol         REAL,
                max_dd           REAL,
                cvar_95          REAL
            )
        """)


def save_holdings(db_path: Path, portfolio_name: str, holdings: dict[str, float]) -> None:
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    rows = [(portfolio_name, ticker.upper(), float(shares), now) for ticker, shares in holdings.items()]
    with sqlite3.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO holdings (portfolio_name, ticker, shares, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(portfolio_name, ticker) DO UPDATE SET
                shares = excluded.shares,
                updated_at = excluded.updated_at
            """,
            rows,
        )


def load_holdings(db_path: Path, portfolio_name: str) -> dict[str, float]:
    if not db_path.exists():
        return {}
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            "SELECT ticker, shares FROM holdings WHERE portfolio_name = ? ORDER BY ticker",
            (portfolio_name,),
        )
        return {ticker: float(shares) for ticker, shares in cur.fetchall()}


def save_snapshot(db_path: Path, portfolio_name: str, period: str, metrics: dict) -> None:
    init_db(db_path)
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO snapshots (
                portfolio_name, recorded_at, period, total_value_usd,
                eff_n_weight, eff_n_risk, avg_corr, div_ratio,
                pc1_share, port_vol, max_dd, cvar_95
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                portfolio_name,
                now,
                period,
                float(metrics["total_value"]),
                float(metrics["eff_n_weight"]),
                float(metrics["eff_n_risk"]),
                float(metrics["avg_corr"]),
                float(metrics["div_ratio"]),
                float(metrics["pc1_share"]),
                float(metrics["port_vol"]),
                float(metrics["max_dd"]),
                float(metrics["cvar_95"]),
            ),
        )

def print_summary(m: dict, period: str = "1y", corr_threshold: float = 0.70, title: str = "PORTFOLIO SUMMARY") -> None:
    print("\n" + "=" * 66)
    print(f"{title} ({len(m['tickers'])} holdings | Est. Value: ${m['total_value']:,.2f})")
    print("=" * 66)

    df = pd.DataFrame({
        "Shares": m["shares"],
        "Last Price": m["prices"],
        "Value ($)": m["values"],
        "Weight (%)": m["weights"] * 100,
        "Ann. Vol (%)": m["vols_ann"] * 100,
        "Risk Share (%)": m["risk_contrib"] * 100,
    })
    print(df.to_string(formatters={
        "Shares": "{:,.4f}".format,
        "Last Price": "${:,.2f}".format,
        "Value ($)": "${:,.2f}".format,
        "Weight (%)": "{:.1f}%".format,
        "Ann. Vol (%)": "{:.1f}%".format,
        "Risk Share (%)": "{:.1f}%".format,
    }))

    print("\n--- Diversification & Stability Metrics ---")
    print(f"Effective N (by dollar weight): {m['eff_n_weight']:.2f} / {len(m['tickers'])}")
    print(f"Effective N (by risk share):    {m['eff_n_risk']:.2f} / {len(m['tickers'])}")
    print(f"Average Pairwise Correlation:    {m['avg_corr']:.2f}")
    print(f"Diversification Ratio:           {m['div_ratio']:.2f}")
    print(f"PC1 Variance Explained:          {m['pc1_share']:.1%}")
    print(f"Annualized Volatility:           {m['port_vol']:.1%}")
    print(f"Maximum Drawdown ({period}):       {m['max_dd']:.1%}")
    print(f"Daily 95% CVaR (Worst 5% avg):   {m['cvar_95']:.2%}")

    print(f"\n--- High-Correlation Pairs (rho >= {corr_threshold:.2f}) ---")
    if not m["high_corr_pairs"]:
        print(f"No pairs found with correlation >= {corr_threshold:.2f}.")
    else:
        for a, b, rho in m["high_corr_pairs"]:
            print(f"  [!] {a:<8} <-> {b:<8} : rho = {rho:.2f}")


def print_delta_table(base: dict, cand_label: str, cand: dict) -> None:
    rows = [
        ("Effective N (weights)", base["eff_n_weight"], cand["eff_n_weight"], "{:+.2f}", True),
        ("Effective N (risk)", base["eff_n_risk"], cand["eff_n_risk"], "{:+.2f}", True),
        ("Avg Pairwise Corr", base["avg_corr"], cand["avg_corr"], "{:+.2f}", False),
        ("Diversification Ratio", base["div_ratio"], cand["div_ratio"], "{:+.2f}", True),
        ("PC1 Variance", base["pc1_share"] * 100, cand["pc1_share"] * 100, "{:+.1f} pp", False),
        ("Annualized Vol", base["port_vol"] * 100, cand["port_vol"] * 100, "{:+.1f} pp", False),
        ("Max Drawdown", base["max_dd"] * 100, cand["max_dd"] * 100, "{:+.1f} pp", True),
        ("Daily 95% CVaR", base["cvar_95"] * 100, cand["cvar_95"] * 100, "{:+.2f} pp", True),
    ]

    print(f"\nImpact of {cand_label} (Base ${base['total_value']:,.0f} -> ${cand['total_value']:,.0f}):")
    print(f"{'Metric':<25} {'Base':>10} {'After':>10} {'Delta':>11} {'Dir'}")
    print("-" * 64)
    for name, b_val, c_val, fmt, higher_is_better in rows:
        delta = c_val - b_val
        if abs(delta) < 1e-6:
            verdict = "="
        else:
            improved = (delta > 0) if higher_is_better else (delta < 0)
            verdict = "BETTER" if improved else "WORSE"

        if "pp" in fmt:
            b_str, c_str = f"{b_val:.1f}%", f"{c_val:.1f}%"
            if "2f" in fmt:
                b_str, c_str = f"{b_val:.2f}%", f"{c_val:.2f}%"
        else:
            b_str, c_str = f"{b_val:.2f}", f"{c_val:.2f}"
        print(f"{name:<25} {b_str:>10} {c_str:>10} {fmt.format(delta):>11} {verdict}")


def prompt_candidate_holdings(ticker: str, closes_pool: pd.DataFrame) -> float | None:
    if ticker not in closes_pool.columns or closes_pool[ticker].dropna().empty:
        print(f"  [x] No usable price data for {ticker}.")
        return None
    price = float(closes_pool[ticker].dropna().iloc[-1])
    mode = input(f"Size {ticker} (last ~${price:.2f}) by [d]ollars or [s]hares? (d/s): ").strip().lower()
    if mode.startswith("s"):
        return prompt_positive_float(f"Shares of {ticker}: ")
    dollars = prompt_positive_float(f"USD amount to add in {ticker}: $")
    return dollars / price


def what_if_loop(holdings: dict[str, float], closes_pool: pd.DataFrame, period: str, corr_threshold: float) -> None:
    while True:
        print("\n=== What-If Diversification Check ===")
        print("  [1] Evaluate adding ONE stock")
        print("  [2] Compare TWO candidate stocks side-by-side")
        print("  [3] Reprint current portfolio summary")
        print("  [q] Quit")
        choice = input("Choose an option: ").strip().lower()

        if choice in ("q", "quit", ""):
            break
        if choice == "3":
            base = compute_metrics(holdings, closes_pool, corr_threshold)
            if base:
                print_summary(base, period, corr_threshold)
            continue

        if choice == "1":
            cand_t = prompt_valid_ticker(set(holdings.keys()), label="candidate ticker")
            if not cand_t:
                continue
            extra_closes = fetch_closes_usd(list(holdings.keys()) + [cand_t], period=period)
            if extra_closes.empty:
                continue
            closes_pool = extra_closes.combine_first(closes_pool)

            cand_shares = prompt_candidate_holdings(cand_t, closes_pool)
            if cand_shares is None:
                continue

            base = compute_metrics(holdings, closes_pool, corr_threshold)
            trial_holdings = {**holdings, cand_t: cand_shares}
            trial = compute_metrics(trial_holdings, closes_pool, corr_threshold)
            if not base or not trial:
                print("  [x] Not enough overlapping history to compare.")
                continue

            print_delta_table(base, f"+{cand_shares:.4f} sh {cand_t}", trial)
            if input("Apply this addition to working portfolio? (y/N): ").strip().lower() == "y":
                holdings = trial_holdings
                save_holdings(DEFAULT_DB_PATH, "main", holdings)
                print(f"  [+] Updated working portfolio with {cand_t}.")


        elif choice == "2":
            t_a = prompt_valid_ticker(set(holdings.keys()), label="candidate A ticker")
            if not t_a:
                continue
            t_b = prompt_valid_ticker(set(holdings.keys()) | {t_a}, label="candidate B ticker")
            if not t_b:
                continue

            extra_closes = fetch_closes_usd(list(holdings.keys()) + [t_a, t_b], period=period)
            if extra_closes.empty:
                continue
            closes_pool = extra_closes.combine_first(closes_pool)

            dollars = prompt_positive_float("Compare both at what USD allocation? $")
            p_a = float(closes_pool[t_a].dropna().iloc[-1])
            p_b = float(closes_pool[t_b].dropna().iloc[-1])

            base = compute_metrics(holdings, closes_pool, corr_threshold)
            m_a = compute_metrics({**holdings, t_a: dollars / p_a}, closes_pool, corr_threshold)
            m_b = compute_metrics({**holdings, t_b: dollars / p_b}, closes_pool, corr_threshold)
            if not base or not m_a or not m_b:
                print("  [x] Not enough overlapping history for one or both candidates.")
                continue

            print_delta_table(base, f"Option A: ${dollars:,.0f} of {t_a}", m_a)
            print_delta_table(base, f"Option B: ${dollars:,.0f} of {t_b}", m_b)

            pick = input(f"Apply winner ([a] {t_a}, [b] {t_b}, or [n]one)? ").strip().lower()
            if pick == "a":
                holdings = {**holdings, t_a: dollars / p_a}
            elif pick == "b":
                holdings = {**holdings, t_b: dollars / p_b}
        else:
            print("  [x] Unknown option.")


def main(period: str = "1y", corr_threshold: float = 0.50, portfolio_name: str = "main") -> None:
    saved = load_holdings(DEFAULT_DB_PATH, portfolio_name)
    if len(saved) == 0:
        print("No saved portfolio found. Starting new portfolio.")
        holdings = collect_portfolio()
    else:
        if input("Found saved portfolio. Reuse existing portfolio? (y/N)").strip().lower() == "y":
            holdings = saved
        else:
            holdings = collect_portfolio()
    save_holdings(DEFAULT_DB_PATH, portfolio_name, holdings)
    if len(holdings) < 2:
        print("\nNeed at least 2 valid tickers to compute diversification metrics.")
        return

    print(f"\nDownloading {period} daily data for {len(holdings)} tickers...")
    closes_pool = fetch_closes_usd(list(holdings.keys()), period=period)
    base = compute_metrics(holdings, closes_pool, corr_threshold=corr_threshold)
    if not base:
        print("Insufficient overlapping price history across tickers.")
        return

    print_summary(base, period=period, corr_threshold=corr_threshold)
    save_snapshot(DEFAULT_DB_PATH, portfolio_name, period, base)
    what_if_loop(holdings, closes_pool, period=period, corr_threshold=corr_threshold)


if __name__ == "__main__":
    main(period="1y", corr_threshold=0.50)
