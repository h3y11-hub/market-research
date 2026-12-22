# Strategy 02: Top-10 Mega-Cap Tech Fear Reversion (`VIX/VIX3M` + `RSI(14)`)

**Status:** **Inconclusive / Unproven Tactical Sleeve** (low turnover, cost-resilient, and `78.10%` win rate over 12 years, but heavy drawdown concentration, hindsight-biased 2015–2024 universe, and weak out-of-sample statistical power at `t ≈ 0.62`)

## Hypothesis
Forced institutional hedging during acute market stress inverts the Cboe VIX term structure (`VIX/VIX3M > 1.05`), temporarily pushing liquid mega-cap tech prices below short-term equilibrium. Restricting entries to individual names that are already pulled back (`RSI(14) < 40`) during curve inversions—and exiting once short-term stress normalizes (`VIX/VIX3M < 0.90`)—targets contrarian relief rallies without fixed percentage TP/SL brackets.

## Rules & Execution Assumptions
- **Universe:** Fixed list of the top 10 US-listed Information Technology stocks by 2024 market cap (`AAPL`, `NVDA`, `MSFT`, `AVGO`, `ORCL`, `CRM`, `CSCO`, `NOW`, `ACN`, `IBM`)
- **Signals (evaluated at `Close[t]`):**
  - **Entry:** `VIX/VIX3M > 1.05` **AND** stock Wilder `RSI(14) < 40` (10% slot per qualifying stock; uninvested slots remain in cash)
  - **Hold:** Existing positions stay open regardless of subsequent stock `RSI(14)` readings
  - **Exit:** `VIX/VIX3M < 0.90` closes all open positions together (no fixed TP, SL, or max-hold time stop)
- **Data Sources:** Auto-adjusted daily OHLC via `yfinance`; daily `VIX` and `VIX3M` closes from Cboe public CDN CSVs
- **Evaluation Split:**
  - `2015-01-01` to `2024-12-31` (~9.98 yrs): **Hindsight-biased** (2024 winners selected retrospectively)
  - `2025-01-01` to `2026-12-22` (~1.96 yrs): **True forward out-of-sample** (universe fixed at year-end 2024)
- **Execution:** Causal `Close[t]` signal filled at `Open[t+1]` (safe from Cboe's 4:15 p.m. ET index close); self-financing long-only, passive intra-trade weight drift, `0%` cash yield; `0` skipped trades due to missing `Open`
- **Baseline Costs:** Flat `2.0 bps/side` (`4.0 bps` round-trip) covering spread, fees, and slippage
- **Turnover Convention:** Two-way (`sum(|w_tgt - w_pre|)`, so one 10%-slot round-trip = `0.20x`)

![Top-10 Tech VIX/VIX3M + RSI(14) Backtest](outputs/top10_tech_vix_rsi.png)

## Full-Period Performance (2015–2026)

| Metric           |   Gross | Net (2.0 bps) | QQQ B&H | SPY B&H |
|------------------|--------:|--------------:|--------:|--------:|
| Total Return     |  90.50% |        89.70% | 618.99% | 333.55% |
| CAGR             |   5.54% |         5.51% |  17.96% |  13.07% |
| Ann. Volatility  |  12.55% |        12.55% |  22.21% |  17.65% |
| Sharpe Ratio     |    0.49 |          0.49 |    0.86 |    0.78 |
| Sortino Ratio    |    0.76 |          0.75 |    1.21 |    1.11 |
| Max Drawdown     | -21.28% |       -21.30% | -35.12% | -33.72% |
| Calmar Ratio     |    0.26 |          0.26 |    0.51 |    0.39 |
| Time-in-Market   |  11.30% |        11.30% |       — |       — |
| Avg Capital Util |   9.72% |         9.72% |       — |       — |
| Ann. Turnover    |   1.76x |         1.76x |       — |       — |
| Trades           |     105 |           105 |       — |       — |
| Trade Win Rate   |       — |        78.10% |       — |       — |
| Avg Trade Return |       — |         6.51% |       — |       — |

*(Note: Sub-period trade counts/win rates display `—` because the multi-asset engine records round-trip ledgers across the full simulation run only.)*

### Sub-Period: 2015–2024 (Hindsight-Biased: 2024 Winners)

| Metric           |   Gross | Net (2.0 bps) | QQQ B&H | SPY B&H |
|------------------|--------:|--------------:|--------:|--------:|
| Total Return     |  71.04% |        70.51% | 436.64% | 239.57% |
| CAGR             |   5.52% |         5.49% |  18.33% |  13.03% |
| Ann. Volatility  |  12.10% |        12.10% |  21.82% |  17.62% |
| Sharpe Ratio     |    0.50 |          0.50 |    0.88 |    0.78 |
| Sortino Ratio    |    0.76 |          0.76 |    1.24 |    1.09 |
| Max Drawdown     | -21.28% |       -21.30% | -35.12% | -33.72% |
| Calmar Ratio     |    0.26 |          0.26 |    0.52 |    0.39 |
| Time-in-Market   |  10.61% |        10.61% |       — |       — |
| Avg Capital Util |   9.05% |         9.05% |       — |       — |
| Ann. Turnover    |   1.55x |         1.55x |       — |       — |
| Trades           |       — |             — |       — |       — |
| Trade Win Rate   |       — |             — |       — |       — |
| Avg Trade Return |       — |             — |       — |       — |

### Sub-Period: 2025–2026 (True Forward Out-of-Sample)

| Metric           |   Gross | Net (2.0 bps) | QQQ B&H | SPY B&H |
|------------------|--------:|--------------:|--------:|--------:|
| Total Return     |  11.38% |        11.25% |  33.98% |  27.68% |
| CAGR             |   5.65% |         5.59% |  16.09% |  13.27% |
| Ann. Volatility  |  14.62% |        14.62% |  24.13% |  17.84% |
| Sharpe Ratio     |    0.45 |          0.44 |    0.74 |    0.79 |
| Sortino Ratio    |    0.74 |          0.74 |    1.08 |    1.17 |
| Max Drawdown     | -14.28% |       -14.28% | -22.77% | -18.76% |
| Calmar Ratio     |    0.40 |          0.39 |    0.71 |    0.71 |
| Time-in-Market   |  14.78% |        14.78% |       — |       — |
| Avg Capital Util |  13.13% |        13.13% |       — |       — |
| Ann. Turnover    |   2.84x |         2.84x |       — |       — |
| Trades           |       — |             — |       — |       — |
| Trade Win Rate   |       — |             — |       — |       — |
| Avg Trade Return |       — |             — |       — |       — |

## Cost Sensitivity (2025–2026 OOS Net)

| Cost/Side |  CAGR | Sharpe |  Max DD |
|----------:|------:|-------:|--------:|
|   0.0 bps | 5.65% |   0.45 | -14.28% |
|   2.0 bps | 5.59% |   0.44 | -14.28% |
|   5.0 bps | 5.50% |   0.44 | -14.28% |
|  10.0 bps | 5.35% |   0.43 | -14.29% |
|  20.0 bps | 5.05% |   0.41 | -14.30% |

## Key Analysis & Post-Mortem

1. **Exposure & active-day diagnostics (low exposure hides extreme active volatility):**
   Headline metrics dilute returns across ~85–89% idle cash days at `0%` yield. Because `RSI(14) < 40` occasionally leaves 1–2 slots unfilled (`Avg Capital Util / Time-in-Market ≈ 85.3–88.8%`, or ~8.5–8.9 of 10 stocks held on active days), scaling approximations use **`Time-in-Market`**—not `Avg Capital Util`—to avoid double-adjusting for partial fills:
   - **Full Period (2015–2026):** Implied active-day volatility `12.55% / sqrt(0.1130) ≈ 37.3%` (**1.68×** `QQQ`'s `22.21%`) and implied active-day Sharpe `0.49 / sqrt(0.1130) ≈ 1.46`.
   - **2015–2024 (biased):** Implied active-day volatility `≈ 37.2%` and active-day Sharpe `≈ 1.54`.
   - **2025–2026 (OOS):** Implied active-day volatility `≈ 38.0%` and active-day Sharpe `≈ 1.14`.
   - *(Note: `sqrt(u)` scaling is approximate whenever slot count fluctuates across active days; verify exact active-day stats directly on `net_returns[gross_exp > 0]`.)*

2. **Low time in market does *not* equal low drawdown risk:**
   Because entries trigger strictly during VIX term-structure inversions, risk is heavily concentrated inside crisis weeks. Despite spending only **10.6–14.8%** of days invested, the strategy absorbed **60.6%** (`-21.30%` vs. `-35.12%`) of `QQQ`'s worst drawdown in 2015–2024 and **62.7%** (`-14.28%` vs. `-22.77%`) in 2025–2026. Calmar ratio trails both benchmarks in every window (`0.26` full period vs. `0.51` `QQQ` / `0.39` `SPY`; `0.39` OOS vs. `0.71` for both).

3. **Very low turnover makes the strategy resilient to panic-open slippage:**
   Annual two-way turnover averages only **1.76x** full period (**1.55x** in 2015–2024, **2.84x** in 2025–2026). At `2.0 bps/side`, full-period fee drag is just `0.03%/yr` (`5.54% → 5.51%`). Crucially, even if wider bid-ask spreads during VIX spikes force `20.0 bps/side` (`40 bps` round-trip), 2025–2026 OOS CAGR slips by only `0.60 pp` (`5.65% → 5.05%`), Sharpe moves from `0.45 → 0.41`, and Max DD barely changes (`-14.28% → -14.30%`). This removes execution friction as the primary risk.

4. **Effective sample size is far smaller than `105` trades:**
   Although `105` round-trip trades (`78.10%` win rate, `+6.51%` average net trade return, inferred avg hold ~28 trading days) looks sizable at first glance, all exits share one market-wide trigger (`VIX/VIX3M < 0.90`). From turnover (`2.84x × 1.96 yrs / 0.20 ≈ 28` stock trades in 2025–2026; `≈ 77` in 2015–2024) and ~8.6–8.9 average slots per wave, those `105` trades cluster into roughly **~12 correlated macro panic episodes** (~3–4 in 2025–2026). Treating 10 concurrent tech trades as independent bets drastically overstates statistical certainty.

5. **Statistical significance & cash-yield caveats:**
   - Because `sqrt(u)` cancels inside the Sharpe *t*-statistic (`t ≈ S_full × sqrt(T)`), full-period `t ≈ 0.49 × sqrt(11.94) ≈ 1.69` (still short of `t = 2.0`, which would take `(2.0 / 0.49)² ≈ 16.7` years at this Sharpe—and even longer after accounting for correlated entries). In the clean 2025–2026 OOS slice, `t ≈ 0.44 × sqrt(1.96) ≈ 0.62`, indistinguishable from noise.
   - Idle cash (`1 - Avg Capital Util`: `90.28%` full period / `86.87%` OOS) earns `0%` in this baseline. As an illustration, applying a flat `4%` risk-free yield to uninvested capital lifts combined return to roughly `~9.3%/yr` full period (`1.0551 × 1.04^0.9028 - 1`) and `~9.3%/yr` OOS (`1.0559 × 1.04^0.8687 - 1`)—still below `QQQ` and `SPY` buy-and-hold on raw CAGR.

6. **Bias check & verdict:**
   Retrospective selection of 2024's tech winners inflates the 2015–2024 baseline (`5.49%` CAGR, `0.50` Sharpe). Encouragingly, performance did not collapse in the clean 2025–2026 forward window (`5.59%` CAGR, `0.44` Sharpe, `0.39` Calmar), though 1.96 years and ~3–4 panic waves cannot confirm a durable edge. As a **standalone** allocation it loses to `QQQ` and `SPY` on CAGR, Sharpe, Sortino, and Calmar; its realistic role is an **unproven, low-turnover panic-reversion sleeve** whose idle capital must earn T-bill carry or pair with an uncorrelated calm-regime strategy.

## Next Validation Steps
- Upgrade `core/multi_backtester.py` to record a full per-trade DataFrame (ticker, entry/exit date, hold days, net return) to verify whether a few outsized winners drove the `6.51%` average trade and report exact sub-period trade counts.
- Run parameter stability sweeps across `VIX/VIX3M` entry/exit thresholds (`1.00–1.10` / `0.85–0.95`) and `RSI(14)` cutoffs (`30–50`) to check for a smooth plateau rather than a brittle threshold spike.
- Test the frozen rule across broader non-tech liquid ETFs (`SPY`, `IWM`, `XLF`, `XLI`) and check a rolling point-in-time universe to remove the 2015–2024 hindsight bias.
- Evaluate real variable T-bill carry on idle cash and compare switching between a calm-market core sleeve (`SPY` or uncorrelated trend) and this strategy during panic spikes.
