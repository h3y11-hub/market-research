from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np

from core.backtester import BacktestResult


def plot_backtest(
    result: BacktestResult,
    title: str,
    save_path: str | Path | None = None,
    log_scale: bool = True,
    rolling_window: int = 252,
) -> None:
    """Generates a 3-panel diagnostic chart (Equity, Drawdown, Rolling Sharpe)."""
    fig, (ax_eq, ax_dd, ax_sh) = plt.subplots(
        3, 1,
        figsize=(12, 9),
        sharex=True,
        gridspec_kw={"height_ratios": [2.2, 1.0, 1.0]},
    )

    # 1. Equity Curve
    ax_eq.plot(result.benchmark_equity.index, result.benchmark_equity,
               label=result.benchmark_label, color="#8c96a5", linewidth=1.4, alpha=0.9)
    ax_eq.plot(result.gross_equity.index, result.gross_equity,
               label="Strategy (Gross)", color="#4c78a8", linewidth=1.3, linestyle="--")
    ax_eq.plot(result.net_equity.index, result.net_equity,
               label=f"Strategy (Net, {result.cost_bps_per_side:.1f} bps/side)",
               color="#1f77b4", linewidth=1.9)
    if log_scale:
        ax_eq.set_yscale("log")
        ax_eq.set_ylabel("Growth of $1 (log)")
    else:
        ax_eq.set_ylabel("Growth of $1")
    ax_eq.set_title(f"{title}  |  Execution: {result.execution}", fontsize=12, fontweight="bold")
    ax_eq.legend(loc="upper left", frameon=False)
    ax_eq.grid(alpha=0.25)

    # 2. Drawdown
    net_dd = result.net_equity.div(result.net_equity.cummax()).sub(1.0)
    bench_dd = result.benchmark_equity.div(result.benchmark_equity.cummax()).sub(1.0)
    ax_dd.fill_between(net_dd.index, net_dd, 0.0, color="#d62728", alpha=0.25, label="Net Drawdown")
    ax_dd.plot(bench_dd.index, bench_dd, color="#8c96a5", linewidth=1.0, linestyle=":",
               label=f"{result.benchmark_label} DD")
    ax_dd.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1.0))
    ax_dd.set_ylabel("Drawdown")
    ax_dd.legend(loc="lower left", frameon=False)
    ax_dd.grid(alpha=0.25)

    # 3. Rolling Sharpe (Net)
    if len(result.net_returns) >= rolling_window:
        roll_mean = result.net_returns.rolling(rolling_window).mean()
        roll_std = result.net_returns.rolling(rolling_window).std(ddof=1)
        roll_sharpe = (roll_mean / roll_std.replace(0.0, np.nan)) * np.sqrt(252)
        ax_sh.plot(roll_sharpe.index, roll_sharpe, color="#2ca02c", linewidth=1.3,
                   label=f"Rolling {rolling_window}d Sharpe (Net)")
        ax_sh.axhline(0.0, color="#333333", linewidth=0.9, linestyle="--")
        ax_sh.legend(loc="upper left", frameon=False)
    else:
        ax_sh.text(0.5, 0.5, f"Insufficient data for {rolling_window}d rolling Sharpe",
                   ha="center", va="center", transform=ax_sh.transAxes)
    ax_sh.set_ylabel("Rolling Sharpe")
    ax_sh.set_xlabel("Date")
    ax_sh.grid(alpha=0.25)

    fig.tight_layout()
    if save_path is not None:
        out = Path(save_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
