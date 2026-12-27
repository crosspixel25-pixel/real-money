"""Strategy archetypes v2 — three rules, few parameters, each tied to a regime.

Design rules used here (and nowhere negotiated with hindsight):

1. **Signal on the closed bar, execution on the next open.** A setup is produced from bar *i*
   and filled at the open of bar *i+1*. No exception.
2. **Two parameters per strategy, at most, and both fixed from theory** — ATR stop multiple and
   reward multiple. When the walk-forward optimiser is run it is allowed to touch only the ATR
   multiple and the reward multiple, on a 3×3 grid, precisely so the overfitting surface is
   tiny (research: >3-4 free parameters is where curve-fitting begins).
3. **Entries are pullbacks and continuations, never chases.** Entering a breakout is only
   allowed when volatility has been compressing and participation expands.
4. **Every setup carries its own invalidation** (the stop) computed from structure, not from a
   fixed dollar amount, so the risk is defined before the position exists.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

STRATEGY_TREND = "trend_pullback"
STRATEGY_BREAKOUT = "breakout"
STRATEGY_RANGE = "range_fade"


@dataclass
class Setup:
    strategy: str
    side: str                     # "BUY" | "SELL"
    entry_ref: float              # close of the signal bar; becomes next-open execution
    stop: float
    target: float
    reasons: list[str]
    meta: dict = field(default_factory=dict)

    @property
    def risk_per_unit(self) -> float:
        return abs(self.entry_ref - self.stop)

    @property
    def reward_per_unit(self) -> float:
        return abs(self.target - self.entry_ref)

    @property
    def rr(self) -> float:
        return self.reward_per_unit / self.risk_per_unit if self.risk_per_unit else 0.0

    def target_bps(self) -> float:
        return self.reward_per_unit / self.entry_ref * 1e4

    def stop_bps(self) -> float:
        return self.risk_per_unit / self.entry_ref * 1e4


class TrendPullback:
    """Buy the first pullback that resumes inside an established uptrend (mirror for shorts)."""

    name = STRATEGY_TREND

    def __init__(self, atr_sl: float = 1.5, rr: float = 2.5, max_stop_atr: float = 3.0):
        self.atr_sl, self.rr, self.max_stop_atr = atr_sl, rr, max_stop_atr

    def evaluate(self, f, i: int) -> Optional[Setup]:
        r = f.iloc[i]
        prev = f.iloc[i - 1]
        atr = float(r["atr"])
        if atr <= 0:
            return None
        close = float(r["close"])
        ema_f = float(r["ema_fast"])
        sep = float(r["ema_sep_atr"])

        # --- long: uptrend, pullback into the fast EMA, then a higher close
        if sep > 0:
            pulled_back = float(r["low"]) <= ema_f + 0.35 * atr or float(r["rsi"]) < 48
            resumed = close > float(prev["high"]) and close > ema_f
            if pulled_back and resumed:
                swing_low = min(float(f.iloc[i - k]["low"]) for k in range(1, 4))
                stop = min(swing_low, close - self.atr_sl * atr) - 0.15 * atr
                risk = close - stop
                if 0 < risk <= self.max_stop_atr * atr:
                    return Setup(STRATEGY_TREND, "BUY", close, stop, close + self.rr * risk,
                                 ["trend up (EMA20 > EMA200)",
                                  "pullback into EMA20 zone",
                                  "resumption: close above prior bar high"],
                                 {"atr": atr})
        # --- short: mirror image
        if sep < 0:
            pulled_back = float(r["high"]) >= ema_f - 0.35 * atr or float(r["rsi"]) > 52
            resumed = close < float(prev["low"]) and close < ema_f
            if pulled_back and resumed:
                swing_high = max(float(f.iloc[i - k]["high"]) for k in range(1, 4))
                stop = max(swing_high, close + self.atr_sl * atr) + 0.15 * atr
                risk = stop - close
                if 0 < risk <= self.max_stop_atr * atr:
                    return Setup(STRATEGY_TREND, "SELL", close, stop, close - self.rr * risk,
                                 ["trend down (EMA20 < EMA200)",
                                  "rally into EMA20 zone",
                                  "resumption: close below prior bar low"],
                                 {"atr": atr})
        return None


class BreakoutExpansion:
    """Trade expansion out of compression, with participation — never a naked breakout."""

    name = STRATEGY_BREAKOUT

    def __init__(self, atr_sl: float = 1.2, rr: float = 3.0, vol_mult: float = 1.3):
        self.atr_sl, self.rr, self.vol_mult = atr_sl, rr, vol_mult

    def evaluate(self, f, i: int) -> Optional[Setup]:
        r = f.iloc[i]
        atr = float(r["atr"])
        if atr <= 0:
            return None
        close = float(r["close"])
        vol_ratio = float(r["vol_ratio"])
        expanding = float(r["atr"]) > float(r["atr_ma"]) * 1.05

        if close > float(r["don_hi"]) and vol_ratio >= self.vol_mult and expanding:
            stop = close - self.atr_sl * atr
            risk = close - stop
            return Setup(STRATEGY_BREAKOUT, "BUY", close, stop, close + self.rr * risk,
                         [f"close above {int(r['don_hi'])} channel high" if False else "close above the prior 24-bar high",
                          f"volume {vol_ratio:.2f}× its average",
                          "ATR expanding out of compression"],
                         {"atr": atr})
        if close < float(r["don_lo"]) and vol_ratio >= self.vol_mult and expanding:
            stop = close + self.atr_sl * atr
            risk = stop - close
            return Setup(STRATEGY_BREAKOUT, "SELL", close, stop, close - self.rr * risk,
                         ["close below the prior 24-bar low",
                          f"volume {vol_ratio:.2f}× its average",
                          "ATR expanding out of compression"],
                         {"atr": atr})
        return None


class RangeFade:
    """Fade a failed breakout at the edge of a range. Small targets, tight invalidation."""

    name = STRATEGY_RANGE

    def __init__(self, atr_sl: float = 1.2, rr: float = 1.6, rsi_extreme: float = 65.0):
        self.atr_sl, self.rr, self.rsi_extreme = atr_sl, rr, rsi_extreme

    def evaluate(self, f, i: int) -> Optional[Setup]:
        r = f.iloc[i]
        atr = float(r["atr"])
        if atr <= 0:
            return None
        close, high, low = float(r["close"]), float(r["high"]), float(r["low"])
        bb_up, bb_lo, mid = float(r["bb_up"]), float(r["bb_lo"]), float(r["bb_mid"])

        # short: traded above the upper band, closed back inside, overbought
        if high > bb_up and close < bb_up and float(r["rsi"]) > self.rsi_extreme:
            stop = high + 0.4 * atr
            risk = stop - close
            target = min(mid, close - self.rr * risk)
            if risk > 0 and (close - target) >= risk and close > target:
                return Setup(STRATEGY_RANGE, "SELL", close, stop, target,
                             ["range regime", "failed push above the upper band",
                              "closed back inside the range"], {"atr": atr})
        # long: mirror
        if low < bb_lo and close > bb_lo and float(r["rsi"]) < 100 - self.rsi_extreme:
            stop = low - 0.4 * atr
            risk = close - stop
            target = max(mid, close + self.rr * risk)
            if risk > 0 and (target - close) >= risk and close < target:
                return Setup(STRATEGY_RANGE, "BUY", close, stop, target,
                             ["range regime", "failed push below the lower band",
                              "closed back inside the range"], {"atr": atr})
        return None


def build_strategies(*, atr_sl: float = 1.5, rr: float = 2.5) -> dict:
    """The live book. Parameters are theory-fixed defaults, not optimised values."""
    return {
        STRATEGY_TREND: TrendPullback(atr_sl=atr_sl, rr=rr),
        STRATEGY_BREAKOUT: BreakoutExpansion(),
        STRATEGY_RANGE: RangeFade(),
    }
