"""Derivatives arithmetic: funding, basis, open interest — and the honest limits of each number.

A perpetual future has no expiry, so the exchange charges *funding* every interval to keep the
contract near spot. Everything below is arithmetic on numbers the exchange publishes; none of it is a
prediction, and none of it is available for a spot-only account.

Reference points (checked against Binance's own documentation and a 2026 write-up of the mechanics):
• funding on Binance USDⓈ-M settles every **8 hours** by default (00:00 / 08:00 / 16:00 UTC), and
  some contracts move to 4h or 1h intervals when the rate hits a cap — so the interval must come from
  the venue, never be assumed.
• the cap is ±2% per interval for most contracts, tighter for majors (BTCUSDT ±0.3%).
• rates are fractions: `0.0001` = 0.01% = 1 basis point per interval.

Because the interval varies, this module never multiplies a rate by "3 per day" silently: the
annualisation takes the interval as an argument and says so in the output.
"""
from __future__ import annotations

from statistics import mean, pstdev

DEFAULT_INTERVAL_HOURS = 8.0


def per_interval(rate: float, interval_hours: float = DEFAULT_INTERVAL_HOURS) -> dict:
    """Normalise one funding rate to a percentage and show what it costs per day/month/year."""
    interval_hours = float(interval_hours or DEFAULT_INTERVAL_HOURS)
    intervals_per_day = 24.0 / interval_hours
    pct = float(rate) * 100.0
    per_day = pct * intervals_per_day
    return {
        "rate": float(rate),
        "pct_per_interval": round(pct, 5),
        "interval_hours": interval_hours,
        "intervals_per_day": round(intervals_per_day, 3),
        "pct_per_day": round(per_day, 5),
        "pct_per_month_30d": round(per_day * 30, 4),
        "apr_pct": round(per_day * 365, 3),
        "who_pays": "longs pay shorts" if rate > 0 else "shorts pay longs" if rate < 0 else "nobody",
    }


def cost_of_holding(rate: float, notional: float, intervals: int,
                    interval_hours: float = DEFAULT_INTERVAL_HOURS) -> dict:
    """What funding costs a position of `notional` held across `intervals` settlements."""
    total = float(rate) * float(notional) * int(intervals)
    return {
        "notional": float(notional), "intervals": int(intervals),
        "cost": round(total, 6), "cost_pct_of_notional": round(total / notional * 100, 5) if notional else None,
        "note": ("this is a cost if you are on the paying side, income if you are on the receiving side; "
                 "the rate is assumed constant, which it almost never is"),
    }


def zscore(current: float, history: list[float]) -> dict:
    """Is this funding rate unusual *for this symbol*? A raw rate means little without that context."""
    hist = [float(h) for h in history if h is not None]
    if len(hist) < 8:
        return {"available": False, "reason": f"need 8+ historical rates, have {len(hist)}"}
    mu, sd = mean(hist), pstdev(hist)
    if sd == 0:
        return {"available": False, "reason": "historical funding is constant — z-score undefined"}
    z = (float(current) - mu) / sd
    return {"available": True, "z": round(z, 3), "mean": round(mu, 6), "sd": round(sd, 6),
            "samples": len(hist),
            "reading": "extreme" if abs(z) >= 2 else "notable" if abs(z) >= 1 else "ordinary"}


def basis_bps(perp_price: float, index_price: float) -> dict:
    """Perpetual above or below its index, in basis points (1 bp = 0.01%)."""
    if not index_price:
        return {"available": False, "reason": "no index price"}
    bps = (float(perp_price) - float(index_price)) / float(index_price) * 10_000
    return {"available": True, "bps": round(bps, 2),
            "state": "premium (perp above spot)" if bps > 0 else "discount (perp below spot)" if bps < 0 else "flat"}


def open_interest_reading(current: float, history: list[float]) -> dict:
    """Open interest alone means nothing; its *change* alongside price is the information.

    4 combinations, stated plainly rather than as a meme:
      OI up + price up    → new money entering long, trend has fuel (but crowded)
      OI up + price down  → new money entering short, trend has fuel (but crowded)
      OI down + price up  → shorts closing, the move is losing fuel
      OI down + price down→ longs closing, the move is losing fuel
    """
    hist = [float(h) for h in history if h is not None]
    if len(hist) < 2 or not current:
        return {"available": False, "reason": "need open-interest history"}
    oi_change = (float(current) - hist[0]) / hist[0] * 100 if hist[0] else 0.0
    return {"available": True, "oi": float(current), "change_pct": round(oi_change, 2),
            "samples": len(hist),
            "note": "pair this with the price change over the same window before reading anything into it"}


def summary(rate: float | None, *, interval_hours: float | None = None,
            history: list[float] | None = None, perp_price: float | None = None,
            index_price: float | None = None) -> dict:
    """One dict for the UI. Every field states whether it was actually available."""
    if rate is None:
        return {"available": False, "reason": "no funding rate was returned for this symbol",
                "note": "spot pairs have no funding; only perpetual futures do"}
    hours = float(interval_hours or DEFAULT_INTERVAL_HOURS)
    out = {"available": True, **per_interval(rate, hours),
           "interval_source": "venue" if interval_hours else "assumed 8h default — the venue did not say"}
    if history:
        out["zscore"] = zscore(rate, history)
    if perp_price is not None and index_price:
        out["basis"] = basis_bps(perp_price, index_price)
    out["note"] = ("funding is a cost of holding, not a signal: a positive rate means longs are paying "
                   "to stay long, which is a crowded-positioning clue at best")
    return out
