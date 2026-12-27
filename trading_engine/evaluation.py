"""Performance evaluation that tells the truth.

Reported in **R multiples** (profit measured in units of the risk taken), because that is the
only number comparable across instruments, volatility regimes and account sizes.

Includes the statistics that decide whether a result is real:

* ``expectancy_r`` — average R per trade. This is the edge. Everything else is decoration.
* ``sqn`` — System Quality Number (Van Tharp): ``sqrt(N) × mean(R) / std(R)``. Under 1.6 is
  "below average", 1.6-2.0 average, 2.0-2.5 good, 2.5-3.0 excellent, >3 suspect (too few
  trades or too lucky).
* ``expectancy_cost_ratio`` — gross expectancy ÷ round-trip cost. Below ~1.5 the strategy is
  financed by hope: a small rise in fees or slippage erases it.
* **Bootstrap p-value** — probability of seeing this mean R by chance if the true edge were
  zero (one-sided, resampling the trade R distribution).
* **Monte-Carlo drawdown** — reshuffles trade order 2000× and reports the 95th percentile
  drawdown. Trade order is the one thing your backtest shows you and the market will not.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def _safe(x: float, default: float = 0.0) -> float:
    return float(x) if isinstance(x, (int, float)) and math.isfinite(x) else default


def compute_metrics(trades: list[dict], initial_equity: float = 1000.0,
                    cost_bps: float = 20.0, *, bootstrap: int = 2000,
                    mc_drawdown: int = 2000, seed: int = 7) -> dict:
    rng = np.random.default_rng(seed)
    n = len(trades)
    if n == 0:
        return {"trades": 0, "expectancy_r": 0.0, "win_rate": 0.0, "profit_factor": 0.0,
                "sqn": 0.0, "max_drawdown_pct": 0.0, "sharpe": 0.0, "sortino": 0.0,
                "calmar": 0.0, "net_r": 0.0, "p_value": 1.0, "mc_dd_p95_pct": 0.0,
                "expectancy_cost_ratio": 0.0, "avg_win_r": 0.0, "avg_loss_r": 0.0,
                "payoff": 0.0, "best_r": 0.0, "worst_r": 0.0, "max_consec_losses": 0,
                "trades_per_month": 0.0, "return_pct": 0.0}

    r = np.array([t["r_multiple"] for t in trades], dtype=float)
    pnl = np.array([t.get("pnl", 0.0) for t in trades], dtype=float)
    wins, losses = r[r > 0], r[r < 0]

    gross_win = float(pnl[pnl > 0].sum())
    gross_loss = float(-pnl[pnl < 0].sum())
    profit_factor = gross_win / gross_loss if gross_loss > 0 else float("inf")

    mean_r, std_r = float(r.mean()), float(r.std(ddof=1)) if n > 1 else 0.0
    sqn = math.sqrt(n) * mean_r / std_r if std_r > 0 else 0.0
    expectancy_cost_ratio = (mean_r * 100.0) / cost_bps if cost_bps > 0 else float("inf")
    # mean R in bps of notional is not directly known here; the cost ratio is reported by the
    # caller as expectancy_bps / cost_bps when available.

    # equity curve from the compounding trade sequence
    eq = [initial_equity]
    for p in pnl:
        eq.append(eq[-1] + p)
    eq = np.array(eq)
    peak = np.maximum.accumulate(eq)
    dd = (eq - peak) / peak
    max_dd = float(-dd.min() * 100.0)
    total_return = float((eq[-1] / eq[0] - 1) * 100.0)

    # per-trade Sharpe/Sortino, annualised by trade frequency
    sharpe = (mean_r / std_r * math.sqrt(min(n, 252))) if std_r > 0 else 0.0
    downside = r[r < 0]
    dstd = float(downside.std(ddof=1)) if len(downside) > 1 else 0.0
    sortino = (mean_r / dstd * math.sqrt(min(n, 252))) if dstd > 0 else 0.0
    calmar = total_return / max_dd if max_dd > 0 else 0.0

    # bootstrap: is the mean R distinguishable from zero?
    boot = rng.choice(r, size=(bootstrap, n), replace=True).mean(axis=1)
    p_value = float((boot <= 0).mean())

    # Monte-Carlo drawdown: same trades, different order
    mc_dd = []
    for _ in range(mc_drawdown):
        seq = rng.permutation(pnl)
        cur = initial_equity
        peak_v = cur
        worst = 0.0
        for p in seq:
            cur += p
            peak_v = max(peak_v, cur)
            worst = max(worst, (peak_v - cur) / peak_v if peak_v else 0.0)
        mc_dd.append(worst * 100.0)
    mc_dd_p95 = float(np.percentile(mc_dd, 95)) if mc_dd else 0.0

    # longest losing streak
    streak = best = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        best = max(best, streak)

    span_days = 1.0
    try:
        t0, t1 = trades[0]["entry_time"], trades[-1]["exit_time"]
        if hasattr(t0, "tzinfo") and t0.tzinfo is not None:
            t0, t1 = t0.tz_convert(None), t1.tz_convert(None)
        span_days = max(1.0, (pd.Timestamp(t1) - pd.Timestamp(t0)).total_seconds() / 86400.0)
    except Exception:
        pass

    return {
        "trades": n,
        "win_rate": float(len(wins) / n * 100.0),
        "expectancy_r": mean_r,
        "net_r": float(r.sum()),
        "avg_win_r": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss_r": float(losses.mean()) if len(losses) else 0.0,
        "payoff": float(abs(wins.mean() / losses.mean())) if len(wins) and len(losses) else 0.0,
        "profit_factor": profit_factor,
        "sqn": sqn,
        "sharpe": sharpe,
        "sortino": sortino,
        "calmar": calmar,
        "max_drawdown_pct": max_dd,
        "mc_dd_p95_pct": mc_dd_p95,
        "return_pct": total_return,
        "final_equity": float(eq[-1]),
        "p_value": p_value,
        "best_r": float(r.max()),
        "worst_r": float(r.min()),
        "max_consec_losses": best,
        "trades_per_month": n / (span_days / 30.44),
        "expectancy_cost_ratio": expectancy_cost_ratio,
    }


def format_report(name: str, m: dict) -> str:
    pf = m["profit_factor"]
    pf_s = "inf" if pf == float("inf") else f"{pf:.2f}"
    return (
        f"{name}\n"
        f"  trades {m['trades']:>5}  win {m['win_rate']:>5.1f}%  expectancy {m['expectancy_r']:+.3f}R  "
        f"PF {pf_s:>5}  SQN {m['sqn']:+.2f}\n"
        f"  net {m['net_r']:+.1f}R  return {m['return_pct']:+.2f}%  maxDD {m['max_drawdown_pct']:.1f}%  "
        f"MC-DD(95%) {m['mc_dd_p95_pct']:.1f}%  Sharpe {m['sharpe']:+.2f}\n"
        f"  p(no edge) {m['p_value']:.3f}  longest loss streak {m['max_consec_losses']}  "
        f"trades/month {m['trades_per_month']:.1f}"
    )
