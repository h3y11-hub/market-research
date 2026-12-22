# Quantitative Research & Backtesting Log

Systematic equity research framework in Python focused on **engineering rigor, causal execution, and honest failure analysis**—not curve-fitted live-alpha claims.

Every strategy runs on the same shared `core/` backtesting, metrics, and plotting package under identical execution, cost, and reporting assumptions so results are directly comparable across single-asset and multi-asset rules.

---

## Core Design & Research Standards

- **Zero look-ahead execution:** All signals are evaluated at `Close[t]` and executed at `Open[t+1]` (`execution="next_open"`). Indicators use strictly trailing data, and missing bars use forward-fill only (`.ffill()`).
- **Transaction costs:** Baseline runs apply a flat **`2.0 bps/side`** (`4.0 bps` round-trip) bundling commissions, half-spread, and slippage. Every strategy also reports a cost-sensitivity sweep across `0.0`, `2.0`, `5.0`, `10.0`, and `20.0 bps/side`.
- **Turnover convention:** **Two-way turnover** (`|w_new - w_prev|` or `sum(|w_tgt - w_pre|)`), annualized by `× 252`. One full portfolio round-trip (`0% → 100% → 0%`) equals `2.0x`.
- **Self-financing multi-asset accounting:** `core/multi_backtester.py` executes sells before buys (no silent leverage above `1.0x`), drifts positions passively between signals, skips trades on missing `Open` prints without dropping positions, and tracks per-stock round-trip returns.
- **Cash & risk-free baseline:** Idle cash earns **`0%`** and Sharpe/Sortino use `rf_annual = 0.0` in headline tables. Active-day diagnostics and T-bill carry estimates are reported separately inside each strategy memo so low-utilization sleeves are never overstated.
- **Statistical honesty:** Strategies are judged on out-of-sample stability, drawdown concentration, turnover resilience, and approximate Sharpe *t*-statistics—not raw headline CAGR alone.

---

## Strategy Index (Net @ `2.0 bps/side`)

| Strategy                                                                                     | Universe & Window | CAGR | Sharpe | Max DD | Time-in-Mkt | Ann. Turnover | Status |
|----------------------------------------------------------------------------------------------| --- | ---: | ---: | ---: | ---: | ---: | --- |
| [01 · QQQ RSI(2) Mean Reversion](strategies/01_qqq_mean_reversion/README.md)                 | `QQQ` · 2015–2026 | 3.42% | 0.44 | -10.64% | 12.79% | 17.58x | Weak standalone / tactical sleeve |
| [02 · Tech Fear Reversion (`VIX/VIX3M` + `RSI`)](strategies/02_top10_tech_vix_rsi/README.md) | Top-10 Tech · 2015–2026\* | 5.51% | 0.49 | -21.30% | 11.30% | 1.76x | Inconclusive (hindsight-biased IS) |
| ↳ *Forward OOS slice only*                                                                   | Top-10 Tech · 2025–2026 | 5.59% | 0.44 | -14.28% | 14.78% | 2.84x | Unproven (`t ≈ 0.62`, low sample) |
| `QQQ` Buy & Hold (Benchmark)                                                                 | `QQQ` · 2015–2026 | 17.96% | 0.86 | -35.12% | 100.0% | — | Reference benchmark |
| `SPY` Buy & Hold (Benchmark)                                                                 | `SPY` · 2015–2026 | 13.07% | 0.78 | -33.72% | 100.0% | — | Reference benchmark |

*\*Strategy 02's 2015–2024 sub-window uses the fixed top 10 US-listed Tech stocks by 2024 market cap (retrospective selection bias). Only `2025–2026` is a true forward out-of-sample window (`QQQ B&H`: 16.09% CAGR / 0.74 Sharpe / -22.77% Max DD; `SPY B&H`: 13.27% CAGR / 0.79 Sharpe / -18.76% Max DD).*

### Key Cross-Strategy Takeaways
- **Low utilization masks active risk:** Both strategies sit in cash ~85–89% of trading days, which pulls headline volatility and Sharpe down by roughly `sqrt(u)`. However, active-day volatility matches or exceeds `QQQ`—especially Strategy 02, which enters during VIX term-structure inversions and absorbed ~61–63% of `QQQ`'s max drawdown across ~11–15% active days.
- **Turnover dictates fragility:** Strategy 01 (`17.58x/yr`) degrades sharply once spreads widen (`0.48 → 0.07` Sharpe from `0 → 20 bps/side`), whereas Strategy 02 (`2.84x/yr` OOS) barely moves (`0.45 → 0.41` Sharpe).
- **Neither beats Buy & Hold standalone:** Both trail `QQQ` and `SPY` on CAGR, Sharpe, Sortino, and Calmar. Their only viable role is as low-overlap tactical sleeves alongside T-bill carry or uncorrelated strategies—pending larger sample sizes.

---

## Repository Structure

```text
Algo Research/
├── README.md                          # Project overview, standards, and strategy index
├── core/
│   ├── __init__.py
│   ├── backtester.py                  # Single-asset causal next-open backtester
│   ├── multi_backtester.py            # Self-financing multi-asset engine & trade ledger
│   ├── metrics.py                     # Unified 13-row metrics & console/Markdown tables
│   └── plots.py                       # 3-panel equity, drawdown & rolling Sharpe charts
└── strategies/
    ├── 01_qqq_mean_reversion/
    │   ├── README.md                  # Hypothesis, tables, cost sweep & post-mortem
    │   ├── strategy.py
    │   └── outputs/
    │       └── qqq_rsi2_backtest.png
    └── 02_top10_tech_vix_rsi/
        ├── README.md                  # Hypothesis, IS/OOS split, diagnostics & post-mortem
        ├── strategy.py
        └── outputs/
            └── top10_tech_vix_rsi.png
            
        
