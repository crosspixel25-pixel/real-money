from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Optional
from ..models import Signal, SymbolInfo, Side
from ..config import InstrumentConfig

class Strategy(ABC):
    name: str = "base"
    description: str = ""
    min_bars: int = 60

    @abstractmethod
    def evaluate(self, symbol: str, snapshot: dict, info: SymbolInfo, cfg: InstrumentConfig) -> Optional[Signal]:
        """Return a Signal or None. snapshot contains causal indicator values for the latest closed bar."""
        ...

    # ---- helpers -------------------------------------------------
    @staticmethod
    def _levels(snapshot, side: Side, price: float, atr: float, sl_mult: float, tp_mult: float):
        if side is Side.BUY:
            return price - atr*sl_mult, price + atr*tp_mult
        return price + atr*sl_mult, price - atr*tp_mult

    def make_signal(self, symbol, side, snapshot, info, cfg, sl_mult=None, tp_mult=None,
                    quality=50.0, confluence=None, conflicts=None, reasons=None) -> Signal:
        atr = snapshot.get("atr") or 0.0
        price = snapshot.get("close") or (info.ask if side is Side.BUY else info.bid)
        sl_mult = cfg.atr_multiplier_sl if sl_mult is None else sl_mult
        tp_mult = cfg.atr_multiplier_tp if tp_mult is None else tp_mult
        sl, tp = self._levels(snapshot, side, price, atr, sl_mult, tp_mult)
        d = info.digits
        # rounding to broker digits can shave the R:R below target - nudge TP outward by 1 tick
        target_rr = tp_mult / sl_mult if sl_mult else 0
        for _ in range(6):
            risk = abs(price - round(sl, d)); reward = abs(round(tp, d) - round(price, d))
            if risk <= 0 or reward / risk + 1e-9 >= target_rr: break
            tp += (info.point * 1) if side is Side.BUY else (-info.point * 1)
        return Signal(
            symbol=symbol, side=side, strategy=self.name, timeframe=cfg.timeframe,
            entry=round(price, d), stop_loss=round(sl, d), take_profit=round(tp, d),
            quality=quality, confluence=confluence or [], conflicts=conflicts or [],
            indicators={k: v for k, v in snapshot.items() if isinstance(v,(int,float,bool))},
            bar_time=str(snapshot.get("bar_time", "")),
            reasons=reasons or [],
        )
