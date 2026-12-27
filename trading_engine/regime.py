"""Market regime classification.

A single strategy cannot work in every market state. Trend-following bleeds in ranges;
mean-reversion gets run over in trends; breakouts fail in compression without expansion.
The professional answer is not "one better indicator" but **routing**: classify the state,
then only run the archetype that has a structural reason to work in it.

Three observables, deliberately few (each is a state, not a direction):

* ``adx``  — strength of directional movement (>= 22 is the textbook trend floor).
* ``ema_sep_atr`` — separation of the 20- and 200-EMA measured in ATR units. Scale-free.
* ``bb_width_rank`` / ``atr_rank`` — percentile position of volatility inside its own last
  168 bars, i.e. compression vs expansion.

States:
    * ``trend_up`` / ``trend_down`` → ``trend_pullback``
    * ``squeeze``                    → ``breakout``
    * ``range``                      → ``range_fade``
    * ``volatile_chop``              → **nothing** (stand aside: whipsaw eats both archetypes)
    * ``neutral``                    → **nothing** (no structural reason to trade)
"""
from __future__ import annotations

from dataclasses import dataclass, field

STRATEGY_TREND = "trend_pullback"
STRATEGY_BREAKOUT = "breakout"
STRATEGY_RANGE = "range_fade"


@dataclass(frozen=True)
class Regime:
    label: str
    allowed: tuple[str, ...]
    notes: str
    detail: dict = field(default_factory=dict)

    @property
    def tradable(self) -> bool:
        return bool(self.allowed)


def classify(row, *, adx_trend: float = 22.0, adx_range: float = 20.0,
             sep_trend: float = 0.5, squeeze_rank: float = 0.25,
             hot_rank: float = 0.85) -> Regime:
    """Classify one bar from its feature row. Pure function — no hidden state."""
    adx_v = float(row["adx"])
    sep = float(row["ema_sep_atr"])
    bbw = float(row["bb_width_rank"])
    atr_rank = float(row["atr_rank"])
    slope = float(row["ema_slow_slope"])
    detail = {"adx": round(adx_v, 1), "ema_sep_atr": round(sep, 2),
              "bb_width_rank": round(bbw, 2), "atr_rank": round(atr_rank, 2),
              "ema_slow_slope_bps": round(slope, 1)}

    # 1. violent chop: high volatility without direction — the most expensive state to trade
    if atr_rank >= hot_rank and adx_v < adx_range:
        return Regime("volatile_chop", (), "high volatility, no direction — stand aside", detail)

    # 2. compression: volatility coiled, waiting for expansion
    if bbw <= squeeze_rank and atr_rank < 0.6:
        return Regime("squeeze", (STRATEGY_BREAKOUT,), "volatility compression — breakout only", detail)

    # 3. trend: strength and separation agree on a direction
    if adx_v >= adx_trend and abs(sep) >= sep_trend:
        if sep > 0 and slope > 0:
            return Regime("trend_up", (STRATEGY_TREND,), "uptrend — buy pullbacks only", detail)
        if sep < 0 and slope < 0:
            return Regime("trend_down", (STRATEGY_TREND,), "downtrend — sell rallies only", detail)
        return Regime("neutral", (), "EMAs separated but slope disagrees — no clear trend", detail)

    # 4. range: no direction, contained volatility
    if adx_v < adx_range and bbw < 0.7 and atr_rank < 0.8:
        return Regime("range", (STRATEGY_RANGE,), "range — fade the edges only", detail)

    return Regime("neutral", (), "no structural edge in this state", detail)
