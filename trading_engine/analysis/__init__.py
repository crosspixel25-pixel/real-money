"""Advanced analysis: price action, volume, derivatives, and the statistics that judge them.

Import surface used by the API and the UI:

    from trading_engine.analysis import full_snapshot
    full_snapshot(df, symbol="BTCUSDT", funding=...)

Everything is pure functions over a pandas frame plus plain numbers — no network calls, no global
state — so it can be unit-tested and reasoned about line by line.
"""
from __future__ import annotations

from . import derivatives, significance, structure
from .structure import volume_profile  # re-exported for convenience

__all__ = ["derivatives", "significance", "structure", "full_snapshot", "volume_profile"]


def full_snapshot(df, symbol: str = "", funding: dict | None = None) -> dict:
    """Structure + volume profile + the momentum/trend indicators in one dict.

    `funding` is whatever the venue returned (or None). It is never invented: if the venue could not
    be reached, the caller passes `{"available": False, "reason": ...}` and that reason is what the
    user sees.
    """
    from trading_engine import indicators as ind

    out = {"symbol": symbol, "available": False}
    if df is None or len(df) < 30:
        out["reason"] = f"need at least 30 bars, got {0 if df is None else len(df)}"
        return out

    close = df["close"]
    ema20, ema50, ema200 = ind.ema(close, 20), ind.ema(close, 50), ind.ema(close, 200)
    macd = ind.macd(close)
    ichi = ind.ichimoku(df)
    last = float(close.iloc[-1])

    out.update({
        "available": True,
        "bars": int(len(df)),
        "last_close": last,
        "indicators": {
            "rsi14": round(float(ind.rsi(close, 14).iloc[-1]), 2),
            "macd": round(float(macd["macd"].iloc[-1]), 8),
            "macd_signal": round(float(macd["signal"].iloc[-1]), 8),
            "macd_histogram": round(float(macd["histogram"].iloc[-1]), 8),
            "ema20": round(float(ema20.iloc[-1]), 8),
            "ema50": round(float(ema50.iloc[-1]), 8),
            "ema200": round(float(ema200.iloc[-1]), 8),
            "atr14": round(float(ind.atr(df, 14).iloc[-1]), 8),
            "atr_pct_of_price": round(float(ind.atr(df, 14).iloc[-1]) / last * 100, 3) if last else None,
            "stochastic_k": round(float(ind.stochastic(df)["k"].iloc[-1]), 2),
            "vwap": round(float(ind.vwap(df).iloc[-1]), 8),
            "ichimoku": {k: (round(v, 8) if isinstance(v, float) else v) for k, v in ichi["state"].items()},
            "fibonacci": ind.fibonacci(df),
        },
        "trend_alignment": _alignment(last, ema20.iloc[-1], ema50.iloc[-1], ema200.iloc[-1]),
        "structure": structure.snapshot(df),
        "funding": funding if funding is not None else {"available": False, "reason": "not requested"},
    })
    return out


def _alignment(price: float, e20: float, e50: float, e200: float) -> dict:
    """Do the moving averages agree with each other? Stated as counts, not as a signal."""
    stack = [price > e20, e20 > e50, e50 > e200]
    up = sum(bool(s) for s in stack)
    return {
        "bullish_count": up, "of": 3,
        "state": "all up" if up == 3 else "all down" if up == 0 else f"{up} of 3 up",
        "note": "alignment describes the current order of the averages; it is not a forecast",
    }
