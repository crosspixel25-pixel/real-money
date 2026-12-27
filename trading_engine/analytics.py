"""Performance statistics shared by the backtester and the live dashboard."""
from __future__ import annotations
import math
import numpy as np
import pandas as pd


def max_drawdown(equity: list[float] | pd.Series) -> tuple[float, float]:
    eq = pd.Series(equity, dtype=float)
    if eq.empty: return 0.0, 0.0
    peak = eq.cummax()
    dd = (eq - peak) / peak.replace(0, np.nan)
    return float(dd.min() * 100 if dd.notna().any() else 0.0), float((eq.iloc[-1] / eq.iloc[0] - 1) * 100 if eq.iloc[0] else 0.0)


def sharpe(returns: list[float], periods_per_year: int = 252) -> float:
    r = np.asarray(returns, dtype=float)
    if r.size < 2 or r.std() == 0: return 0.0
    return float(r.mean() / r.std() * math.sqrt(periods_per_year))


def sortino(returns, periods_per_year=252):
    r = np.asarray(returns, dtype=float)
    downside = r[r < 0]
    if downside.size < 2 or r.std() == 0 or downside.std() == 0: return 0.0
    return float(r.mean() / downside.std() * math.sqrt(periods_per_year))


def stats_from_trades(trades: list[dict], start_equity: float = 100.0) -> dict:
    """trades: [{profit, entry_time?, exit_time?, r_multiple?}]"""
    if not trades:
        return {"trades": 0, "wins": 0, "losses": 0, "win_rate": 0.0, "profit": 0.0, "profit_factor": 0.0,
                "expectancy": 0.0, "avg_win": 0.0, "avg_loss": 0.0, "avg_rr": 0.0, "max_drawdown_pct": 0.0,
                "return_pct": 0.0, "sharpe": 0.0, "sortino": 0.0, "equity_curve": [start_equity],
                "gross_profit": 0.0, "gross_loss": 0.0}
    profits = [float(t.get("profit", 0.0)) for t in trades]
    wins = [p for p in profits if p > 0]; losses = [p for p in profits if p <= 0]
    eq = [start_equity]
    for p in profits: eq.append(eq[-1] + p)
    rets = [p / eq[i] for i, p in enumerate(profits)] if start_equity else []
    gross_profit = sum(wins); gross_loss = abs(sum(losses))
    dd, ret = max_drawdown(eq)
    rs = [t.get("r_multiple") for t in trades if t.get("r_multiple") is not None]
    return {
        "trades": len(trades), "wins": len(wins), "losses": len(losses),
        "win_rate": round(len(wins) / len(trades) * 100, 2) if trades else 0.0,
        "profit": round(sum(profits), 2),
        "gross_profit": round(gross_profit, 2), "gross_loss": round(gross_loss, 2),
        "profit_factor": round(gross_profit / gross_loss, 2) if gross_loss else (round(gross_profit, 2) if gross_profit else 0.0),
        "expectancy": round(sum(profits) / len(trades), 4),
        "avg_win": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "avg_rr": round(float(np.mean(rs)), 2) if rs else 0.0,
        "max_drawdown_pct": round(dd, 2), "return_pct": round(ret, 2),
        "sharpe": round(sharpe(rets), 2), "sortino": round(sortino(rets), 2),
        "equity_curve": [round(x, 2) for x in eq],
        "final_equity": round(eq[-1], 2),
    }


def monthly_performance(trades: list[dict]) -> list[dict]:
    buckets: dict[str, float] = {}
    for t in trades:
        ts = str(t.get("close_time") or t.get("exit_time") or "")
        key = ts[:7] if len(ts) >= 7 else "unknown"
        buckets[key] = buckets.get(key, 0.0) + float(t.get("profit", 0.0))
    return [{"month": k, "profit": round(v, 2)} for k, v in sorted(buckets.items())]


def daily_performance(trades: list[dict]) -> list[dict]:
    buckets: dict[str, float] = {}
    for t in trades:
        ts = str(t.get("close_time") or t.get("exit_time") or "")
        key = ts[:10] if len(ts) >= 10 else "unknown"
        buckets[key] = buckets.get(key, 0.0) + float(t.get("profit", 0.0))
    return [{"date": k, "profit": round(v, 2)} for k, v in sorted(buckets.items())]
