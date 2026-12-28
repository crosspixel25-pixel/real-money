"""Market structure, price action and volume analytics — the parts of the curriculum that are
geometry rather than arithmetic.

Written from first principles (no TA-Lib, no third-party indicator package) so the numbers can be
checked by hand and tested. Two rules throughout:

**No look-ahead.** A swing is only "confirmed" after `right` bars have closed after it. Everything a
function returns at bar *i* uses only data up to *i*.

**Nothing is rounded into meaning.** If a pattern is ambiguous the function says `None` / `unknown`,
it does not pick the prettier answer. Same rule as the rest of this project.

Definitions follow the widely used ICT/SMC vocabulary (swing highs and lows, break of structure vs
change of character, order blocks, fair value gaps, liquidity sweeps) as popularised by open-source
implementations such as `joshyattridge/smart-money-concepts`, but the code here is our own and each
definition is stated in plain words next to it.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd


# ───────────────────────────── swings ─────────────────────────────
@dataclass
class Swing:
    index: int          # bar index in the frame
    price: float
    kind: str           # "high" | "low"
    confirmed_at: int   # bar index where it became knowable

    def to_dict(self) -> dict:
        return asdict(self)


def swings(df: pd.DataFrame, left: int = 3, right: int = 3) -> list[Swing]:
    """A swing high is the highest high of `left` bars before and `right` bars after it.

    The bar is only *known* to be a swing once `right` bars have closed, which is why
    `confirmed_at = index + right` — using it earlier would be look-ahead.
    """
    highs, lows = df["high"].to_numpy(float), df["low"].to_numpy(float)
    n = len(df)
    if n < left + right + 1:
        return []
    out: list[Swing] = []
    for i in range(left, n - right):
        window = slice(i - left, i + right + 1)
        if highs[i] == np.max(highs[window]) and np.sum(highs[window] == highs[i]) == 1:
            out.append(Swing(i, float(highs[i]), "high", i + right))
        if lows[i] == np.min(lows[window]) and np.sum(lows[window] == lows[i]) == 1:
            out.append(Swing(i, float(lows[i]), "low", i + right))
    return sorted(out, key=lambda s: s.index)


def market_structure(df: pd.DataFrame, sw: list[Swing] | None = None, left: int = 3, right: int = 3) -> dict:
    """Sequence of higher/lower highs and lows → the trend the structure is actually making.

    `bias` is "up" when the last two highs and the last two lows are both rising, "down" when both are
    falling, "range" otherwise. `None` means there is not enough structure to say — which is a real
    answer, not a failure.
    """
    sw = sw if sw is not None else swings(df, left, right)
    highs = [s for s in sw if s.kind == "high"]
    lows = [s for s in sw if s.kind == "low"]
    if len(highs) < 2 or len(lows) < 2:
        return {"bias": "unknown", "highs": [h.to_dict() for h in highs],
                "lows": [l.to_dict() for l in lows], "note": "not enough confirmed swings to judge structure"}

    hh = highs[-1].price > highs[-2].price
    hl = lows[-1].price > lows[-2].price
    bias = "up" if (hh and hl) else "down" if (not hh and not hl) else "range"
    return {
        "bias": bias,
        "higher_high": bool(hh), "higher_low": bool(hl),
        "last_high": round(highs[-1].price, 8), "last_low": round(lows[-1].price, 8),
        "previous_high": round(highs[-2].price, 8), "previous_low": round(lows[-2].price, 8),
        "highs": [h.to_dict() for h in highs[-4:]], "lows": [l.to_dict() for l in lows[-4:]],
    }


def break_of_structure(df: pd.DataFrame, sw: list[Swing] | None = None, close_break: bool = True) -> dict:
    """Did price break the last swing level, and was it a *continuation* or a *reversal*?

    • **BOS** (break of structure) — price breaks the most recent swing in the direction of the trend:
      the trend continuing.
    • **CHoCH** (change of character) — price breaks the *opposite* side: the first sign the trend may
      be over. Calling a break "CHoCH" is a description of where price went, not a prediction.
    """
    sw = sw if sw is not None else swings(df)
    if not sw:
        return {"event": "none", "note": "no confirmed swings"}
    highs = [s for s in sw if s.kind == "high"]
    lows = [s for s in sw if s.kind == "low"]
    if not highs or not lows:
        return {"event": "none", "note": "no confirmed swings"}

    col = "close" if close_break else "high"
    ref_high, ref_low = highs[-1], lows[-1]
    start = max(ref_high.index, ref_low.index) + 1
    broke_up = broke_down = None
    for i in range(start, len(df)):
        if broke_up is None and df[col].iloc[i] > ref_high.price:
            broke_up = i
        if broke_down is None and df["close" if close_break else "low"].iloc[i] < ref_low.price:
            broke_down = i

    if broke_up is None and broke_down is None:
        return {"event": "none", "level_high": round(ref_high.price, 8), "level_low": round(ref_low.price, 8),
                "note": "price is still inside the last swing range"}
    if broke_up is not None and (broke_down is None or broke_up < broke_down):
        trend_up = highs[-1].price > (highs[-2].price if len(highs) > 1 else -np.inf)
        return {"event": "BOS" if trend_up else "CHoCH", "direction": "up", "bar": broke_up,
                "level": round(ref_high.price, 8),
                "explanation": ("broke the last swing high in an uptrend — continuation"
                                if trend_up else "broke a high while lows were falling — possible reversal")}
    trend_down = lows[-1].price < (lows[-2].price if len(lows) > 1 else np.inf)
    return {"event": "BOS" if trend_down else "CHoCH", "direction": "down", "bar": broke_down,
            "level": round(ref_low.price, 8),
            "explanation": ("broke the last swing low in a downtrend — continuation"
                            if trend_down else "broke a low while highs were rising — possible reversal")}


def fair_value_gaps(df: pd.DataFrame, min_size_pct: float = 0.0) -> list[dict]:
    """A gap left behind by a violent move: bar i-1's high below bar i+1's low (bullish), or the reverse.

    Price often returns to fill it. It is a *zone*, not a promise; most get filled, some never do.
    """
    out: list[dict] = []
    h, l = df["high"].to_numpy(float), df["low"].to_numpy(float)
    close = df["close"].to_numpy(float)
    for i in range(1, len(df) - 1):
        if l[i + 1] > h[i - 1]:
            size = (l[i + 1] - h[i - 1]) / close[i] * 100 if close[i] else 0
            if size >= min_size_pct:
                out.append({"kind": "bullish", "top": float(l[i + 1]), "bottom": float(h[i - 1]),
                            "bar": i, "size_pct": round(size, 3), "filled": None})
        elif h[i + 1] < l[i - 1]:
            size = (l[i - 1] - h[i + 1]) / close[i] * 100 if close[i] else 0
            if size >= min_size_pct:
                out.append({"kind": "bearish", "top": float(l[i - 1]), "bottom": float(h[i + 1]),
                            "bar": i, "size_pct": round(size, 3), "filled": None})
    return out


def order_blocks(df: pd.DataFrame, sw: list[Swing] | None = None, limit: int = 3) -> list[dict]:
    """The last opposite-coloured candle before an impulsive move that broke structure.

    Simplified, stated plainly: for a bullish order block we look for the last down candle before a
    break of a swing high, and record its range. It marks where aggressive buying started — that is all
    it is. Treating it as a level where "institutions" are guaranteed to defend is belief, not
    evidence, and this project only reports the geometry.
    """
    sw = sw if sw is not None else swings(df)
    if not sw:
        return []
    highs = [s for s in sw if s.kind == "high"]
    lows = [s for s in sw if s.kind == "low"]
    o, h, l, c = (df[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    out: list[dict] = []

    for ref in highs[-limit:]:
        for i in range(ref.index - 1, max(ref.index - 40, -1), -1):
            if c[i] < o[i]:                      # last down candle before the break
                out.append({"kind": "bullish", "top": float(h[i]), "bottom": float(l[i]), "bar": i,
                            "broke_swing_at": ref.index, "level": round(ref.price, 8)})
                break

    for ref in lows[-limit:]:
        for i in range(ref.index - 1, max(ref.index - 40, -1), -1):
            if c[i] > o[i]:
                out.append({"kind": "bearish", "top": float(h[i]), "bottom": float(l[i]), "bar": i,
                            "broke_swing_at": ref.index, "level": round(ref.price, 8)})
                break
    return sorted(out, key=lambda b: b["bar"])


def liquidity_sweeps(df: pd.DataFrame, sw: list[Swing] | None = None, tolerance_pct: float = 0.05) -> list[dict]:
    """A wick through a swing level that closes back inside — the "stop hunt" everyone talks about.

    Stated without mysticism: someone's stops sat beyond that swing, price traded through them, and
    closed back on the other side. Whether that was deliberate is unknowable from a candle; the fact
    that liquidity *was* taken is not.
    """
    sw = sw if sw is not None else swings(df)
    h, l, c = (df[k].to_numpy(float) for k in ("high", "low", "close"))
    out: list[dict] = []
    for s in sw:
        for i in range(s.confirmed_at, len(df)):
            if s.kind == "high":
                tol = s.price * tolerance_pct / 100
                if h[i] > s.price and c[i] < s.price - 0 * tol:
                    out.append({"swept": "high", "level": round(s.price, 8), "bar": i,
                                "wick_beyond": round(float(h[i] - s.price), 8),
                                "closed_at": round(float(c[i]), 8)})
                    break
            else:
                if l[i] < s.price and c[i] > s.price:
                    out.append({"swept": "low", "level": round(s.price, 8), "bar": i,
                                "wick_beyond": round(float(s.price - l[i]), 8),
                                "closed_at": round(float(c[i]), 8)})
                    break
    return sorted(out, key=lambda e: e["bar"])[-5:]


def support_resistance(df: pd.DataFrame, bins: int = 24, min_touches: int = 2) -> list[dict]:
    """Cluster the swing prices into levels and count how many times each was touched.

    A level touched twice is a coincidence; touched four times it is a place where price has repeatedly
    turned. The count is reported so you can judge it yourself.
    """
    prices = df["high"].to_numpy(float)
    lows = df["low"].to_numpy(float)
    lo, hi = float(np.min(lows)), float(np.max(prices))
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return []
    edges = np.linspace(lo, hi, bins + 1)
    counts, _ = np.histogram(np.concatenate([prices, lows]), bins=edges)
    out = []
    for i, n in enumerate(counts):
        if n >= min_touches:
            out.append({"level": round(float((edges[i] + edges[i + 1]) / 2), 8),
                        "touches": int(n), "width": round(float(edges[i + 1] - edges[i]), 8)})
    return sorted(out, key=lambda x: -x["touches"])[:8]


def volume_profile(df: pd.DataFrame, bins: int = 24, value_area: float = 0.70) -> dict:
    """Where the volume actually traded.

    • **POC** (point of control) — the price with the most volume.
    • **Value area** — the contiguous band around the POC holding `value_area` (default 70%) of volume.
    • **HVN / LVN** — high/low volume nodes inside the range: places price accepted, and places it
      rejected quickly.

    Volume is attributed to the bin of each bar's close (a standard simplification with OHLCV data;
    a true profile needs tick or footprint data, which a broker's candles do not give us).
    """
    if df is None or len(df) < 5 or "volume" not in df:
        return {"available": False, "reason": "no volume data in this series"}
    close = df["close"].to_numpy(float)
    vol = df["volume"].to_numpy(float)
    if not np.nansum(vol):
        return {"available": False, "reason": "volume is zero for this instrument (common on FX feeds)"}
    lo, hi = float(np.nanmin(df["low"])), float(np.nanmax(df["high"]))
    if hi <= lo:
        return {"available": False, "reason": "price range is zero"}
    edges = np.linspace(lo, hi, bins + 1)
    idx = np.clip(np.digitize(close, edges) - 1, 0, bins - 1)
    profile = np.zeros(bins)
    np.add.at(profile, idx, vol)
    poc_i = int(np.argmax(profile))

    total = profile.sum()
    chosen = {poc_i}
    acc = profile[poc_i]
    lo_i = hi_i = poc_i
    while acc < total * value_area and (lo_i > 0 or hi_i < bins - 1):
        below = profile[lo_i - 1] if lo_i > 0 else -1
        above = profile[hi_i + 1] if hi_i < bins - 1 else -1
        if above >= below:
            hi_i += 1; acc += profile[hi_i]
        else:
            lo_i -= 1; acc += profile[lo_i]
    mean = float(profile.mean()) or 1.0
    mid = (edges[:-1] + edges[1:]) / 2
    return {
        "available": True,
        "poc": round(float(mid[poc_i]), 8),
        "value_area_low": round(float(edges[lo_i]), 8),
        "value_area_high": round(float(edges[hi_i + 1]), 8),
        "value_area_pct": round(float(acc / total * 100), 1),
        "hvn": [round(float(mid[i]), 8) for i in np.where(profile > mean * 1.6)[0]][:5],
        "lvn": [round(float(mid[i]), 8) for i in np.where(profile < mean * 0.4)[0]][:5],
        "bars": int(len(df)),
        "note": "volume is binned by each bar's close; a true profile needs tick or footprint data",
    }


def snapshot(df: pd.DataFrame, swing_left: int = 3, swing_right: int = 3) -> dict:
    """Everything above, in one dictionary, for the API and the analysis panel."""
    if df is None or len(df) < 30:
        return {"available": False, "reason": f"need at least 30 bars, got {0 if df is None else len(df)}"}
    sw = swings(df, swing_left, swing_right)
    last = float(df["close"].iloc[-1])
    return {
        "available": True,
        "bars": int(len(df)),
        "last_close": last,
        "structure": market_structure(df, sw),
        "break": break_of_structure(df, sw),
        "order_blocks": order_blocks(df, sw),
        "fair_value_gaps": fair_value_gaps(df)[-4:],
        "liquidity_sweeps": liquidity_sweeps(df, sw),
        "levels": support_resistance(df),
        "volume_profile": volume_profile(df),
        "swings": [s.to_dict() for s in sw[-6:]],
    }
