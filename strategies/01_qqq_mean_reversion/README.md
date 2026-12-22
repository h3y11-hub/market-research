# Strategy 01: QQQ Short-Term Mean Reversion (`RSI(2)` + `SMA(200)`)

**Status:** **Weak Standalone / Candidate Tactical Sleeve** (high win rate & shallow drawdown, but high turnover, low utilization, and statistically unconfirmed edge at `t ≈ 1.52`)

## Hypothesis
Liquid equity index ETFs in primary uptrends frequently experience brief, forced-selling pullbacks that snap back within a few sessions. Buying `QQQ` on extreme short-term oversold readings (`RSI(2) < 10`) only while above its long-term trend (`SMA(200)`), and exiting on the initial relief bounce (`SMA(5)`), targets fast mean reversion while avoiding prolonged bear-market drawdowns.

## Rules & Execution Assumptions
- **Instrument:** `QQQ` (auto-adjusted daily OHLC via `yfinance`)
- **Parameters (fixed pre-test, textbook Connors-style defaults):** `rsi_period=2`, `rsi_entry=10.0`, `trend_ma=200`, `exit_ma=5`
- **Window:** `2015-01-01` to `2026-12-22` (~11.9 trading years; 2014 warmup excluded)
- **Execution:** Causal `Close[t]` signal filled at `Open[t+1]`; 100% long or 100% cash (0% cash yield)
- **Baseline Costs:** Flat `2.0 bps/side` (`4.0 bps` round-trip) covering spread, fees, and slippage
- **Turnover Convention:** Two-way (`|w_new - w_prev|`, so one full round-trip = `2.0x`)

![QQQ RSI(2) Mean Reversion Backtest](outputs/qqq_rsi2_backtest.png)

## Full-Period Performance (2015–2026)

| Metric           |   Gross | Net (2.0 bps) | QQQ B&H | SPY B&H |
|------------------|--------:|--------------:|--------:|--------:|
| Total Return     |  55.78% |        49.37% | 618.99% | 333.55% |
| CAGR             |   3.78% |         3.42% |  17.96% |  13.07% |
| Ann. Volatility  |   8.43% |         8.43% |  22.21% |  17.65% |
| Sharpe Ratio     |    0.48 |          0.44 |    0.86 |    0.78 |
| Sortino Ratio    |    0.68 |          0.62 |    1.21 |    1.11 |
| Max Drawdown     | -10.27% |       -10.64% | -35.12% | -33.72% |
| Calmar Ratio     |    0.37 |          0.32 |    0.51 |    0.39 |
| Time-in-Market   |  12.79% |        12.79% |       — |       — |
| Avg Capital Util |  12.79% |        12.79% |       — |       — |
| Ann. Turnover    |  17.58x |        17.58x |       — |       — |
| Trades           |     105 |           105 |       — |       — |
| Trade Win Rate   |  70.48% |        70.48% |       — |       — |
| Avg Trade Return |   0.44% |         0.40% |       — |       — |

## Cost Sensitivity (Full Period Net)

| Cost/Side |  CAGR | Sharpe |  Max DD |
|----------:|------:|-------:|--------:|
|   0.0 bps | 3.78% |   0.48 | -10.27% |
|   2.0 bps | 3.42% |   0.44 | -10.64% |
|   5.0 bps | 2.87% |   0.38 | -11.20% |
|  10.0 bps | 1.97% |   0.27 | -12.81% |
|  20.0 bps | 0.19% |   0.07 | -18.39% |

## Key Analysis & Post-Mortem

1. **Low headline numbers reflect low exposure—not calm trades:**
   With only **12.79%** time in market (~32 active trading days/year, ~**3.7 trading days/trade** across 105 trades), headline volatility (`8.43%`) and Sharpe (`0.44`) are pulled down by $\sqrt{u} \approx 0.358$ from the ~87% idle cash days at 0% return. Backing out cash days gives:
   - **Implied active-day volatility:** $8.43\% / \sqrt{0.1279} \approx \mathbf{23.57\%}$ — slightly *higher* than `QQQ B&H` (`22.21%`), since entries trigger into short-term selloffs.
   - **Implied active-day Sharpe (`Rf=0`):** $0.44 / \sqrt{0.1279} \approx \mathbf{1.23}$ net (`1.34` gross).

2. **Turnover drag is the strategy's main structural weakness:**
   At **17.58x** annual two-way turnover (`~8.8` round-trips/year) and only **0.44%** gross profit per trade, execution friction eats edge linearly:
   - At `2.0 bps/side`, drag is `0.36%/yr` (`17.58 × 0.02% ≈ 0.35%`).
   - At `10.0 bps/side`, nearly half of CAGR disappears (`3.78% → 1.97%`).
   - At `20.0 bps/side` (`40 bps` round-trip), average trade edge is virtually wiped out (`0.19%` CAGR, Sharpe `0.07`), and Max Drawdown worsens from `-10.27%` to `-18.39%` as costs compound inside losing streaks.
   - Strategy survival depends strictly on tight-spread execution (liquid ETFs like `QQQ` during calm/liquid opens—not wide-spread single names).

3. **Classic mean-reversion payoff skew:**
   A **70.48%** win rate paired with a modest **+0.40%** net average trade and **-10.64%** Max Drawdown indicates left-skewed returns: many small, quick rebounds offset by occasional sharp losses when a dip extends further before crossing `SMA(5)`.

4. **Statistical significance & cash-yield caveats:**
   - Across ~11.94 years, the approximate Sharpe *t*-statistic is $t \approx 0.44 \sqrt{11.94} \approx \mathbf{1.52}$ net (`1.66` gross)—below the standard `t = 2.0` bar. At this standalone Sharpe, confirming the edge statistically would require roughly $(2.0/0.44)^2 \approx \mathbf{21}$ years on `QQQ` alone.
   - Idle cash earns **0%** in this baseline. In a higher-rate regime, parking the 87.21% idle balance in T-bills substantially improves total return (for illustration, a flat `4%` risk-free yield on idle time adds roughly `~3.5%/yr` to raw CAGR), though in near-zero rate years (2015–2021) that uplift vanishes.

5. **Bias check & verdict:**
   Using textbook pre-2010 `RSI(2)` / `SMA(200)` / `SMA(5)` defaults avoids curve-fitting to 2015–2026, though `QQQ`'s unusually strong 2015–2026 secular uptrend (`17.96%` CAGR vs. `13.07%` for `SPY`) flatters long-only mean reversion. As a **standalone** allocation, this fails to beat `QQQ` or `SPY` on CAGR, Sharpe, or Calmar (`0.32` vs. `0.51` / `0.39`). Its viable role is strictly as a **low-overlap, high-win-rate tactical sleeve** alongside uncorrelated strategies—not a standalone replacement for buy-and-hold.

## Next Validation Steps
- Run the exact frozen rule across broader non-tech ETFs (`SPY`, `IWM`, `XLF`, `XLI`) to multiply trade count and test whether the edge generalizes beyond `QQQ`.
- Split performance by macro regime (bull years vs. 2022 bear market) to verify the `SMA(200)` filter actually kept exposure down during sustained drawdowns.
- Re-run with variable T-bill yield on idle cash (`excess Sharpe` over real `Rf`) and compare against a simple calm-market core sleeve.
