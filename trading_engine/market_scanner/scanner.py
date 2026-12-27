"""Market scanner: live quotes, spread, volatility, trend, session and tradability."""
from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from ..sessions import current_session, is_market_open, session_open
from ..technical_analysis.snapshot import prepare, snapshot_at
from ..indicators import atr as atr_fn, ema as ema_fn


@dataclass
class ScanRow:
    symbol: str; asset_class: str; bid: float; ask: float; spread_points: float
    change_pct: float; direction: str; atr_pct: float; session: str
    tradable: bool; status: str; timeframe: str

    def to_dict(self): return self.__dict__.copy()


class MarketScanner:
    def __init__(self, broker, instrument_manager, session_filter_enabled: bool = True):
        self.broker = broker
        self.im = instrument_manager
        self.session_filter_enabled = session_filter_enabled

    def scan(self) -> list[dict]:
        rows: list[dict] = []
        for cfg in self.im.enabled():
            try:
                info = self.broker.symbol_info(cfg.symbol)
                if info is None: continue
                tick = self.broker.tick(cfg.symbol)
                bid = tick.get("bid", info.bid) if tick else info.bid
                ask = tick.get("ask", info.ask) if tick else info.ask
                df = self.broker.rates(cfg.symbol, cfg.timeframe, 250)
                change = 0.0; direction = "flat"; atr_pct = 0.0; trend_ok = False
                if df is not None and len(df) > 30:
                    prepared = prepare(df)
                    snap = snapshot_at(prepared, len(prepared) - 1)
                    if snap["close"]:
                        atr_pct = snap["atr"] / snap["close"] * 100
                    if len(df) > 24:
                        prev = df["close"].iloc[-24]
                        change = (df["close"].iloc[-1] - prev) / prev * 100 if prev else 0.0
                    direction = "up" if snap["ema9"] > snap["ema21"] > snap["ema50"] else (
                                 "down" if snap["ema9"] < snap["ema21"] < snap["ema50"] else "range")
                    trend_ok = snap["adx"] > 20
                spread_pts = ((ask - bid) / info.point) if info.point else 0.0
                sess_open = (is_market_open(cfg.sessions, cfg.asset_class)
                             if self.session_filter_enabled else True)
                reasons = []
                if spread_pts > cfg.max_spread_points: reasons.append("spread too wide")
                if not sess_open: reasons.append("outside session")
                if not trend_ok: reasons.append("weak trend (ADX<20)")
                if atr_pct < cfg.min_atr_pct * 100: reasons.append("volatility too low")
                if atr_pct > cfg.max_atr_pct * 100: reasons.append("volatility too high")
                rows.append(ScanRow(
                    cfg.symbol, cfg.asset_class, float(bid), float(ask), round(float(spread_pts), 1), round(float(change), 3),
                    direction, round(float(atr_pct), 3), current_session(), not reasons,
                    "tradable" if not reasons else "blocked: " + ", ".join(reasons), cfg.timeframe).to_dict())
            except Exception as e:
                rows.append(ScanRow(cfg.symbol, cfg.asset_class, 0, 0, 0, 0, "error", 0,
                                    current_session(), False, f"error: {e}", cfg.timeframe).to_dict())
        return rows
