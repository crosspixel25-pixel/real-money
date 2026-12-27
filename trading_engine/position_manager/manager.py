"""Position lifecycle: break-even, ATR trailing stop, time stop, protective exits."""
from __future__ import annotations
from dataclasses import dataclass
from ..models import Position, Side, SymbolInfo

@dataclass
class TrailConfig:
    breakeven_at_r: float = 1.0     # move SL to entry after 1R profit
    trail_start_r: float = 1.2      # start trailing after 1.2R
    trail_atr_mult: float = 1.0     # trail distance = ATR * mult
    max_duration_min: int = 1440    # time stop (24h)
    enabled: bool = True


class PositionManager:
    def __init__(self, broker, trail: TrailConfig | None = None):
        self.broker = broker
        self.trail = trail or TrailConfig()

    def manage(self, atr_lookup, on_event=None) -> list[dict]:
        """Called every cycle. Returns list of actions taken."""
        actions: list[dict] = []
        if not self.trail.enabled: return actions
        for pos in self.broker.positions():
            info = self.broker.symbol_info(pos.symbol)
            if info is None: continue
            atr = atr_lookup(pos.symbol) or 0.0
            risk = abs(pos.entry_price - pos.stop_loss) or (atr * 1.5)
            if risk <= 0: continue
            direction = 1 if pos.side is Side.BUY else -1
            move = (pos.current_price - pos.entry_price) * direction
            r_multiple = move / risk
            new_sl = pos.stop_loss

            # break-even
            if r_multiple >= self.trail.breakeven_at_r:
                be = pos.entry_price
                if (pos.side is Side.BUY and be > (pos.stop_loss or 0)) or \
                   (pos.side is Side.SELL and (pos.stop_loss == 0 or be < pos.stop_loss)):
                    new_sl = be
            # ATR trail
            if atr > 0 and r_multiple >= self.trail.trail_start_r:
                cand = pos.current_price - direction * atr * self.trail.trail_atr_mult
                if (pos.side is Side.BUY and cand > new_sl) or (pos.side is Side.SELL and (new_sl == 0 or cand < new_sl)):
                    new_sl = cand
            new_sl = round(new_sl, info.digits)
            if new_sl != pos.stop_loss and new_sl != 0:
                # never widen risk
                if pos.side is Side.BUY and new_sl < pos.stop_loss: continue
                if pos.side is Side.SELL and pos.stop_loss and new_sl > pos.stop_loss: continue
                res = self.broker.modify_position(pos.ticket, new_sl, pos.take_profit)
                if res.ok:
                    actions.append({"action": "trail", "ticket": pos.ticket, "symbol": pos.symbol,
                                    "old_sl": pos.stop_loss, "new_sl": new_sl, "r_multiple": round(r_multiple, 2)})
                    if on_event: on_event("position_modified", actions[-1])
            # time stop
            if pos.duration_sec > self.trail.max_duration_min * 60:
                res = self.broker.close_position(pos.ticket)
                if res.ok:
                    actions.append({"action": "time_stop_close", "ticket": pos.ticket, "symbol": pos.symbol})
                    if on_event: on_event("position_closed", actions[-1])
        return actions
