"""Public venue data: funding rates and mark prices, straight from the exchange.

Only public endpoints are used — no key, no account, nothing that can move money. When the request
fails (no route from this host, geo-block, rate limit) the failure is returned as data, because a
missing number must never look like a zero.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import derivatives

FAPI = "https://fapi.binance.com"          # Binance USDⓈ-M futures, public market data
SPOT = "https://api.binance.com"
SOURCE = "Binance USDⓈ-M public REST (no key required)"


def _get(base: str, path: str, params: dict | None = None, timeout: float = 8.0):
    url = base + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"User-Agent": "bomeki/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _iso(ms) -> str | None:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat(timespec="seconds")
    except Exception:
        return None


def funding_snapshot(symbol: str, history_limit: int = 30, fetcher=_get) -> dict:
    """Current funding, the recent history that gives it context, and the next settlement time."""
    sym = (symbol or "").upper()
    if not sym:
        return {"available": False, "reason": "no symbol given", "source": SOURCE}
    try:
        mark = fetcher(FAPI, "/fapi/v1/premiumIndex", {"symbol": sym})
        history = fetcher(FAPI, "/fapi/v1/fundingRate", {"symbol": sym, "limit": history_limit})
    except Exception as e:                                   # 451, DNS, timeout, 400 for a spot-only pair
        return {"available": False, "source": SOURCE,
                "reason": f"{type(e).__name__}: {e}",
                "note": ("if this says 451 the venue is blocking this host's region; if it says 400 the "
                         "symbol may not have a perpetual contract")}
    rate = float(mark.get("lastFundingRate") or 0.0)
    rates = [float(h.get("fundingRate")) for h in history if h.get("fundingRate") is not None]
    out = derivatives.summary(rate, interval_hours=None, history=rates,
                              perp_price=float(mark.get("markPrice") or 0) or None,
                              index_price=float(mark.get("indexPrice") or 0) or None)
    out.update({
        "symbol": sym,
        "source": SOURCE,
        "mark_price": float(mark.get("markPrice") or 0) or None,
        "index_price": float(mark.get("indexPrice") or 0) or None,
        "next_funding_at": _iso(mark.get("nextFundingTime")),
        "history_points": len(rates),
        "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    return out


def order_book(symbol: str, limit: int = 20, fetcher=_get) -> dict:
    """Top of book and a simple imbalance reading — depth, not direction."""
    try:
        book = fetcher(SPOT, "/api/v3/depth", {"symbol": (symbol or "").upper(), "limit": int(limit)})
    except Exception as e:
        return {"available": False, "source": "Binance spot public REST", "reason": f"{type(e).__name__}: {e}"}
    bids = [(float(p), float(q)) for p, q in book.get("bids", [])]
    asks = [(float(p), float(q)) for p, q in book.get("asks", [])]
    if not bids or not asks:
        return {"available": False, "reason": "empty book"}
    bid_vol = sum(q for _, q in bids)
    ask_vol = sum(q for _, q in asks)
    spread = asks[0][0] - bids[0][0]
    return {
        "available": True, "source": "Binance spot public REST",
        "best_bid": bids[0][0], "best_ask": asks[0][0],
        "spread": round(spread, 8),
        "spread_bps": round(spread / asks[0][0] * 10_000, 3) if asks[0][0] else None,
        "bid_volume": round(bid_vol, 6), "ask_volume": round(ask_vol, 6),
        "imbalance_pct": round((bid_vol - ask_vol) / (bid_vol + ask_vol) * 100, 2),
        "note": "imbalance is a snapshot of resting orders, not a prediction; it can be pulled in milliseconds",
    }
