"""In-trade management: break-even, partial take-profit, ATR trail, time stop.

Why this exists: entry quality decides whether you have an edge; **exit management decides how
much of it you keep.** The rules here are conservative and mechanical, and they share one
property that matters for risk accounting — the stop only ever moves in your favour, so the
worst case of an open trade can never grow after entry.

Rules (defaults chosen to be survivable, not optimal):
    * +1.0R  → stop to break-even, and take half off (banks something, removes the loss risk)
    * +1.5R  → trail the remainder at 2 × ATR behind the extreme
    * 48 bars without reaching 0.5R → close at market (the setup did not work; free the capital)
    * the trailing stop is never loosened, even if volatility expands
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ManagedPosition:
    side: str                  # BUY | SELL
    entry: float
    stop: float
    target: float
    qty: float
    bars_held: int = 0
    initial_risk_per_unit: float = 0.0
    moved_to_be: bool = False
    partial_done: bool = False
    best_price: float = 0.0    # MFE in price terms
    worst_price: float = 0.0   # MAE
    realised_r: float = 0.0    # from partials
    open_qty: float = 0.0
    events: list = field(default_factory=list)

    def __post_init__(self):
        if not self.initial_risk_per_unit:
            self.initial_risk_per_unit = abs(self.entry - self.stop)
        if not self.open_qty:
            self.open_qty = self.qty
        if not self.best_price:
            self.best_price = self.entry
        if not self.worst_price:
            self.worst_price = self.entry

    # ---------------------------------------------------------------- helpers
    @property
    def is_long(self) -> bool:
        return self.side.upper() == "BUY"

    def r_multiple(self, price: float) -> float:
        if self.initial_risk_per_unit <= 0:
            return 0.0
        moved = (price - self.entry) if self.is_long else (self.entry - price)
        return moved / self.initial_risk_per_unit


class TradeManager:
    def __init__(self, be_at_r: float = 1.0, trail_after_r: float = 1.5,
                 trail_atr: float = 2.0, partial_at_r: float = 1.0,
                 partial_fraction: float = 0.5, time_stop_bars: int = 48,
                 time_stop_min_r: float = 0.5):
        self.be_at_r = be_at_r
        self.trail_after_r = trail_after_r
        self.trail_atr = trail_atr
        self.partial_at_r = partial_at_r
        self.partial_fraction = partial_fraction
        self.time_stop_bars = time_stop_bars
        self.time_stop_min_r = time_stop_min_r

    def on_bar(self, pos: ManagedPosition, *, high: float, low: float, close: float, atr: float):
        """Advance one bar.

        Returns ``(exit_price | None, reason | None)``. Ordering inside the bar is deliberately
        pessimistic: if the bar touches both the stop and the target, the **stop** is assumed to
        have been hit first. Backtests that assume otherwise flatter themselves by a wide margin.
        """
        pos.bars_held += 1
        # --- track excursions
        if pos.is_long:
            pos.best_price = max(pos.best_price, high)
            pos.worst_price = min(pos.worst_price, low)
            hit_stop = low <= pos.stop
            hit_target = high >= pos.target
        else:
            pos.best_price = min(pos.best_price, low)
            pos.worst_price = max(pos.worst_price, high)
            hit_stop = high >= pos.stop
            hit_target = low <= pos.target

        if hit_stop:
            return pos.stop, "stop"
        if hit_target:
            return pos.target, "target"

        r_now = pos.r_multiple(close)

        # --- break-even + first partial
        if not pos.moved_to_be and r_now >= self.be_at_r:
            pos.stop = pos.entry
            pos.moved_to_be = True
            pos.events.append(("break_even", round(pos.entry, 8)))
            if not pos.partial_done and self.partial_fraction > 0:
                frac = min(self.partial_fraction, 1.0)
                pos.realised_r += r_now * frac
                pos.open_qty *= (1 - frac)
                pos.partial_done = True
                pos.events.append(("partial", frac))

        # --- ATR trail after the trade has proven itself
        if r_now >= self.trail_after_r and atr > 0:
            if pos.is_long:
                new_stop = pos.best_price - self.trail_atr * atr
                if new_stop > pos.stop:
                    pos.stop = new_stop
                    pos.events.append(("trail", round(new_stop, 8)))
            else:
                new_stop = pos.best_price + self.trail_atr * atr
                if new_stop < pos.stop:
                    pos.stop = new_stop
                    pos.events.append(("trail", round(new_stop, 8)))

        # --- time stop: dead money blocks the next setup
        if pos.bars_held >= self.time_stop_bars and r_now < self.time_stop_min_r:
            return close, "time_stop"

        return None, None
