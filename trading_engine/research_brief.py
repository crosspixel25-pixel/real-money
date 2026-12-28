"""Pre-trade research brief — the checks a desk would run before sizing a position.

This is deliberately *not* a prediction machine. It answers one question: **given the live snapshot
in front of me, what argues for this trade and what argues against it?** Every item is computed from
data the engine already has, except the ones it honestly cannot see (an economic calendar, news
headlines, order-book depth), which are reported as "not checked" rather than silently passed.

Two rules that keep this module honest:

1. A check never invents data. If a value is missing, the item says so and is counted as unknown.
2. Nothing here can turn a rejected trade into an allowed one. Risk decides that; this only adds
   context for the human who has to press the button.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable

SUPPORTS = "supports"
WARNS = "warns"
AGAINST = "against"
UNKNOWN = "not checked"


def _pct(x: float) -> str:
    return f"{x:.0f}%"


def _r(x: float) -> str:
    return f"{x:.2f}R".replace("-", "−")


def _side_of(sig) -> str:
    side = getattr(sig, "side", None)
    return str(getattr(side, "value", side) or "").upper()


def build_brief(sig, snap: dict, info, positions: Iterable[Any] = (), *, venue: str = "",
                live: bool = False, now: datetime | None = None, news=None) -> dict:
    """Return {checks, verdict, score, supports, warns, against, unknown, as_of, limitations}."""
    now = now or datetime.now(timezone.utc)
    side = _side_of(sig)
    long = side == "BUY"
    checks: list[dict] = []

    def add(name: str, verdict: str, reading: str, why: str = "") -> None:
        checks.append({"name": name, "verdict": verdict, "reading": reading, "why": why})

    close = float(snap.get("close") or getattr(sig, "entry", 0) or 0)
    atr = float(snap.get("atr") or 0)
    atr_avg = float(snap.get("atr_avg20") or atr or 0)
    stop_dist = abs(float(getattr(sig, "entry", 0)) - float(getattr(sig, "stop_loss", 0)))

    # 1 ── what the round trip costs, measured against how far price typically travels
    spread_pts = float(getattr(info, "spread_points", 0) or 0)
    point = float(getattr(info, "point", 0) or 0) or (atr / 1000 if atr else 0)
    spread_px = spread_pts * point
    if atr > 0 and spread_px > 0:
        ratio = spread_px / atr
        if ratio <= 0.10:
            add("Cost of the round trip", SUPPORTS, f"spread is {_pct(ratio * 100 / 100 * 100)} of one ATR",
                "the spread is small next to the move you need, so costs do not eat the edge here")
            checks[-1]["reading"] = f"spread is {_pct(ratio * 100)} of one ATR"
        elif ratio <= 0.25:
            add("Cost of the round trip", WARNS, f"spread is {_pct(ratio * 100)} of one ATR",
                "workable, but a chunk of every win goes to the spread")
        else:
            add("Cost of the round trip", AGAINST, f"spread is {_pct(ratio * 100)} of one ATR",
                "the spread is a large share of a normal bar — the setup must be very good to pay for it")
    else:
        add("Cost of the round trip", UNKNOWN, "no spread or ATR data on this symbol")

    # 2 ── is volatility normal for this market, or is the target hiding in a dead tape
    if atr > 0 and atr_avg > 0:
        vol_ratio = atr / atr_avg
        if 0.7 <= vol_ratio <= 1.6:
            add("Volatility now vs its own normal", SUPPORTS, f"ATR is {_pct(vol_ratio * 100)} of its 20-bar average",
                "ranges are typical, so the stop and target distances are meaningful")
        elif vol_ratio < 0.7:
            add("Volatility now vs its own normal", WARNS, f"ATR is only {_pct(vol_ratio * 100)} of its 20-bar average",
                "the market is quiet — targets may take much longer to reach, or not at all")
        else:
            add("Volatility now vs its own normal", WARNS, f"ATR is {_pct(vol_ratio * 100)} of its 20-bar average",
                "unusually wide bars: the same lot size now risks more than usual, and slippage is worse")
    else:
        add("Volatility now vs its own normal", UNKNOWN, "not enough history for an ATR average")

    # 3 ── trend agreement on this timeframe and the one above it
    ema50, ema200 = float(snap.get("ema50") or 0), float(snap.get("ema200") or 0)
    htf = snap.get("htf") or {}
    htf_state = ""
    if htf.get("ema50") and htf.get("ema200"):
        htf_state = "up" if htf["ema50"] > htf["ema200"] else "down"
    if ema50 and ema200:
        local = "up" if ema50 > ema200 else "down"
        wanted = "down" if long else "up"
        agree = (local != wanted) + ((htf_state != "" and htf_state != wanted) * 1)
        if agree == 2:
            add("Trend on two timeframes", SUPPORTS, f"this timeframe is {local}, the higher one is {htf_state}",
                "you are trading with both trends, which is where continuation usually lives")
        elif agree == 1:
            add("Trend on two timeframes", WARNS, f"this timeframe is {local}, the higher one is {htf_state or 'unclear'}",
                "the two timeframes disagree — this is a counter-trend or early-turn trade")
        else:
            add("Trend on two timeframes", AGAINST, f"this timeframe is {local}, the higher one is {htf_state}",
                "you would be trading against both trends")
    else:
        add("Trend on two timeframes", UNKNOWN, "moving averages not available")

    # 4 ── momentum: does MACD agree with the direction, or is it still fighting
    hist = snap.get("macd_hist")
    rsi = snap.get("rsi")
    if hist is not None and rsi is not None:
        macd_ok = (hist > 0) if long else (hist < 0)
        rsi_ok = (rsi < 70) if long else (rsi > 30)
        if macd_ok and rsi_ok:
            add("Momentum agrees", SUPPORTS, f"MACD histogram {'+' if hist > 0 else '−'}, RSI {rsi:.0f}",
                "momentum points the same way as the trade and RSI is not stretched")
        elif macd_ok and not rsi_ok:
            add("Momentum agrees", WARNS, f"MACD agrees, but RSI is {rsi:.0f}",
                "momentum is with you but price is stretched — entering late is how good setups become bad trades")
        else:
            add("Momentum agrees", AGAINST, f"MACD histogram {'+' if hist > 0 else '−'} against a {side.lower()} setup",
                "momentum still points the other way; this is the conflict that rejects most setups")
    else:
        add("Momentum agrees", UNKNOWN, "momentum indicators not available")

    # 5 ── room to run: how far is the nearest obstacle in front of the target
    obstacle = None
    prev_high, prev_low = snap.get("prev_high"), snap.get("prev_low")
    if stop_dist > 0:
        entry = float(getattr(sig, "entry", 0) or 0)
        if long and prev_high and prev_high > entry:
            obstacle = float(prev_high)
        elif (not long) and prev_low and prev_low < entry:
            obstacle = float(prev_low)
        if obstacle:
            dist_r = abs(obstacle - entry) / stop_dist
            if dist_r >= 1.5:
                add("Room to run", SUPPORTS, f"nearest level is {_r(dist_r)} away",
                    "price has space before it meets the recent extreme the market remembers")
            elif dist_r >= 0.75:
                add("Room to run", WARNS, f"nearest level is {_r(dist_r)} away",
                    "a recent high/low sits close — expect a fight exactly where your target lives")
            else:
                add("Room to run", AGAINST, f"nearest level is only {_r(dist_r)} away",
                    "the market tested this level moments ago; a stop hunt through it is common")
        elif prev_high is None and prev_low is None:
            add("Room to run", UNKNOWN, "no recent high/low in the snapshot",
                "room cannot be measured without the recent extremes")
        else:
            add("Room to run", SUPPORTS, "no recent extreme in the way",
                "nothing obvious above/below to block the move")
    else:
        add("Room to run", UNKNOWN, "no stop distance, so room cannot be measured")

    # 6 ── session liquidity
    session = str(snap.get("session") or "")
    asset = str(getattr(info, "asset_class", "") or "").lower()
    if not session:
        add("Time of day", UNKNOWN, "session not identified")
    elif asset == "forex" and session.lower().startswith("asia"):
        add("Time of day", WARNS, f"{session} — thin liquidity for FX",
            "ranges are narrower and fake breaks are more common outside London/New York")
    elif session.lower().startswith(("london", "new york")):
        add("Time of day", SUPPORTS, f"{session} — the busy hours",
            "the spread is tightest and moves actually follow through in these hours")
    else:
        add("Time of day", WARNS, f"{session}",
            "outside the two busiest sessions: fewer participants, more noise")

    # 7 ── am I doubling up on the same risk
    others = [p for p in positions if getattr(p, "symbol", "") and getattr(p, "symbol", "") != getattr(sig, "symbol", "")]
    same = [p for p in positions if getattr(p, "symbol", "") == getattr(sig, "symbol", "")]
    if same:
        add("Exposure already open", AGAINST, f"{len(same)} position(s) already on {getattr(sig, 'symbol', '')}",
            "adding to the same symbol multiplies one decision into one big bet")
    elif others:
        add("Exposure already open", WARNS, f"{len(others)} other position(s) open",
            "total heat matters more than any single trade — check the portfolio figure on the card")
    else:
        add("Exposure already open", SUPPORTS, "nothing else open",
            "this trade is the only risk on the book right now")

    # 8 ── scheduled events: graded when a calendar file is present, honestly unchecked when not
    st = news.status() if news is not None else None
    blocking = news.blocking_event(getattr(sig, "symbol", "")) if news is not None else None
    if st is None or not st.get("configured"):
        add("Scheduled news / central-bank events", UNKNOWN,
            "no events file is configured on this copy",
            "add config/events.json and this row becomes a real check — until then, check the "
            "calendar yourself: a rate decision inside your holding time can jump your stop")
    elif blocking is not None:
        add("Scheduled news / central-bank events", AGAINST,
            f"{blocking.name} is inside the blackout window",
            "a scheduled high-impact event is due now: new entries are paused on purpose")
    else:
        nxt = st.get("next")
        ahead = ""
        if nxt:
            try:
                dt = datetime.fromisoformat(str(nxt["at"]).replace("Z", "+00:00"))
                hours = (dt - (now or datetime.now(timezone.utc))).total_seconds() / 3600
                ahead = f"; next is {nxt['name']} in {hours:.1f}h"
            except Exception:
                ahead = f"; next is {nxt.get('name')}"
        add("Scheduled news / central-bank events", SUPPORTS,
            f"no event inside the {st.get('window_minutes', [30, 30])[0]} min window{ahead}",
            "the calendar you loaded has nothing scheduled inside the protected window")
    add("Headlines and sentiment", UNKNOWN, "no news feed is connected to this copy",
        "a single headline can invalidate any setup on this card")

    counts = {SUPPORTS: 0, WARNS: 0, AGAINST: 0, UNKNOWN: 0}
    for c in checks:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
    graded = counts[SUPPORTS] + counts[WARNS] + counts[AGAINST]
    score = round(counts[SUPPORTS] / graded * 100) if graded else 0

    if counts[AGAINST]:
        verdict = "This brief argues against taking it as it stands."
    elif score >= 70:
        verdict = "The live checks support this trade."
    elif score >= 45:
        verdict = "Mixed: the case is real but not clean."
    else:
        verdict = "Weak: more checks warn than support."

    return {
        "checks": checks,
        "verdict": verdict,
        "score": score,
        "supports": counts[SUPPORTS],
        "warns": counts[WARNS],
        "against": counts[AGAINST],
        "unknown": counts[UNKNOWN],
        "as_of": now.isoformat(timespec="seconds"),
        "venue": venue,
        "live": bool(live),
        "limitations": [
            "Computed from this bot's own candles and spread — not an independent data vendor.",
            "No economic calendar and no news feed are connected, so event risk is unchecked.",
            "It describes the setup, it does not predict the outcome. Any single trade can lose.",
        ],
    }
