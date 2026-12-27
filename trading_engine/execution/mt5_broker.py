"""Real MetaTrader 5 adapter. Requires Windows + MetaTrader 5 terminal + MetaTrader5 package.

No mock fallback here on purpose: if MT5 is unavailable every call raises BrokerUnavailable
so the API can surface the real error instead of fabricating fills.
"""
from __future__ import annotations
import logging, time
from datetime import datetime, timezone
import pandas as pd
from ..models import AccountState, ExecutionResult, Position, Side, SymbolInfo
from ..timeframes import MT5_TF
from .base import BaseBroker

log = logging.getLogger("bomeki.mt5")

try:
    import MetaTrader5 as mt5  # type: ignore
    MT5_AVAILABLE = True
except Exception:  # pragma: no cover - only on Windows VPS
    mt5 = None
    MT5_AVAILABLE = False


class BrokerUnavailable(RuntimeError): pass


class MT5Broker(BaseBroker):
    name = "MetaTrader5"

    def __init__(self, path: str = "", login: int = 0, password: str = "", server: str = "",
                 magic: int = 20260101, retries: int = 3):
        self.path, self.login, self.password, self.server = path, login, password, server
        self.magic = magic; self.retries = retries
        self._connected = False

    # ---------- connection ----------
    def connect(self) -> bool:
        if not MT5_AVAILABLE:
            raise BrokerUnavailable("MetaTrader5 package not installed (Windows-only). "
                                    "Deploy the execution service to a Windows VPS.")
        kwargs = {}
        if self.path: kwargs["path"] = self.path
        if self.login: kwargs.update(login=int(self.login), password=self.password, server=self.server)
        for attempt in range(1, self.retries + 1):
            if mt5.initialize(**kwargs):
                self._connected = True
                ai = mt5.account_info()
                if ai is None:
                    log.error("initialize ok but account_info failed: %s", mt5.last_error())
                    self._connected = False
                else:
                    log.info("Connected to MT5 %s account %s (%s)", ai.server, ai.login, "DEMO" if ai.trade_mode == 0 else "REAL")
                    return True
            log.warning("MT5 init attempt %s/%s failed: %s", attempt, self.retries, mt5.last_error())
            time.sleep(2 * attempt)
        self._connected = False
        return False

    def ensure_connection(self) -> bool:
        if self._connected and MT5_AVAILABLE and mt5.terminal_info() is not None:
            return True
        log.warning("MT5 connection dropped - reconnecting")
        return self.connect()

    def shutdown(self) -> None:
        if MT5_AVAILABLE:
            mt5.shutdown()
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected and MT5_AVAILABLE and mt5.terminal_info() is not None

    # ---------- data ----------
    def account(self) -> AccountState:
        if not self.connected and not self.ensure_connection():
            raise BrokerUnavailable("MT5 not connected")
        ai = mt5.account_info()
        if ai is None: raise BrokerUnavailable(f"account_info failed {mt5.last_error()}")
        return AccountState(login=ai.login, server=ai.server, currency=ai.currency, balance=ai.balance,
                            equity=ai.equity, margin=ai.margin, free_margin=ai.margin_free,
                            margin_level=ai.margin_level or 0.0, leverage=ai.leverage,
                            mode="demo" if ai.trade_mode == 0 else "real", peak_equity=ai.equity)

    def symbols(self) -> list[str]:
        if not self.connected and not self.ensure_connection(): return []
        return [s.name for s in (mt5.symbols_get() or [])]

    def symbol_info(self, symbol: str) -> SymbolInfo | None:
        if not self.connected and not self.ensure_connection(): return None
        si = mt5.symbol_info(symbol)
        if si is None:
            for cand in (symbol + "m", symbol + ".raw", symbol + ".pro"):
                si = mt5.symbol_info(cand)
                if si is not None: break
        if si is None: return None
        if not si.visible: mt5.symbol_select(si.name, True)
        return SymbolInfo(symbol=si.name, digits=si.digits, point=si.point, tick_size=si.trade_tick_size or si.point,
                          tick_value=si.trade_tick_value, contract_size=si.trade_contract_size,
                          volume_min=si.volume_min, volume_max=si.volume_max, volume_step=si.volume_step,
                          stops_level_points=si.trade_stops_level, freeze_level_points=si.trade_freeze_level,
                          spread_points=float(si.spread), bid=si.bid, ask=si.ask,
                          trade_mode=["disabled","longonly","shortonly","closeonly","full"][min(4, si.trade_mode)])

    def tick(self, symbol: str) -> dict:
        if not self.connected and not self.ensure_connection(): return {}
        t = mt5.symbol_info_tick(symbol)
        if t is None: return {}
        return {"bid": t.bid, "ask": t.ask, "last": t.last, "volume": t.volume,
                "time": datetime.fromtimestamp(t.time, timezone.utc).isoformat()}

    def rates(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame | None:
        if not self.connected and not self.ensure_connection(): return None
        tf = MT5_TF.get(timeframe)
        if tf is None: raise ValueError(f"unsupported timeframe {timeframe}")
        arr = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        if arr is None or len(arr) == 0: return None
        df = pd.DataFrame(arr)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        return df.set_index("time").rename(columns={"tick_volume": "volume"})

    # ---------- trading ----------
    def positions(self) -> list[Position]:
        if not self.connected and not self.ensure_connection(): return []
        out = []
        for p in mt5.positions_get() or []:
            out.append(Position(ticket=p.ticket, symbol=p.symbol,
                                side=Side.BUY if p.type == 0 else Side.SELL, volume=p.volume,
                                entry_price=p.price_open, stop_loss=p.sl, take_profit=p.tp,
                                open_time=datetime.fromtimestamp(p.time, timezone.utc).isoformat(),
                                current_price=p.price_current, profit=p.profit + p.swap,
                                swap=p.swap, strategy=p.comment, comment=p.comment, magic=p.magic))
        return out

    def _filling_mode(self, symbol: str):
        si = mt5.symbol_info(symbol)
        mode = si.filling_mode if si else 1
        return mt5.ORDER_FILLING_FOK if mode & 1 else mt5.ORDER_FILLING_IOC

    def market_order(self, symbol, side, volume, sl, tp, comment="", magic=None, deviation=20) -> ExecutionResult:
        if not self.connected and not self.ensure_connection():
            return ExecutionResult(False, message="broker not connected")
        tick = mt5.symbol_info_tick(symbol)
        if tick is None: return ExecutionResult(False, message=f"no tick for {symbol}")
        price = tick.ask if side is Side.BUY else tick.bid
        req = {"action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": float(volume),
               "type": mt5.ORDER_TYPE_BUY if side is Side.BUY else mt5.ORDER_TYPE_SELL,
               "price": price, "sl": float(sl), "tp": float(tp), "deviation": deviation,
               "magic": magic or self.magic, "comment": comment[:26], "type_time": mt5.ORDER_TIME_GTC,
               "type_filling": self._filling_mode(symbol)}
        res = mt5.order_send(req)
        if res is None:
            return ExecutionResult(False, message=f"order_send returned None: {mt5.last_error()}", request=req)
        ok = res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED)
        if not ok:
            log.error("order failed retcode=%s comment=%s", res.retcode, res.comment)
        # broker-side confirmation: verify the position actually exists
        if ok:
            time.sleep(0.15)
            found = [p for p in (mt5.positions_get(symbol=symbol) or []) if p.magic == (magic or self.magic)]
            ok = len(found) > 0
        return ExecutionResult(ok=ok, ticket=getattr(res, "order", 0), price=getattr(res, "price", price),
                               volume=getattr(res, "volume", volume), retcode=res.retcode, message=res.comment,
                               request=req, raw={"retcode": res.retcode, "deal": getattr(res,"deal",0)})

    def pending_order(self, symbol, side, volume, price, sl, tp, order_type="limit", comment="", magic=None) -> ExecutionResult:
        if not self.connected and not self.ensure_connection():
            return ExecutionResult(False, message="broker not connected")
        if order_type == "limit":
            t = mt5.ORDER_TYPE_BUY_LIMIT if side is Side.BUY else mt5.ORDER_TYPE_SELL_LIMIT
        else:
            t = mt5.ORDER_TYPE_BUY_STOP if side is Side.BUY else mt5.ORDER_TYPE_SELL_STOP
        req = {"action": mt5.TRADE_ACTION_PENDING, "symbol": symbol, "volume": float(volume), "type": t,
               "price": float(price), "sl": float(sl), "tp": float(tp), "magic": magic or self.magic,
               "comment": comment[:26], "type_time": mt5.ORDER_TIME_GTC, "type_filling": self._filling_mode(symbol)}
        res = mt5.order_send(req)
        if res is None: return ExecutionResult(False, message=str(mt5.last_error()), request=req)
        ok = res.retcode in (mt5.TRADE_RETCODE_DONE, mt5.TRADE_RETCODE_PLACED)
        return ExecutionResult(ok=ok, ticket=res.order, price=price, volume=volume, retcode=res.retcode,
                               message=res.comment, request=req)

    def modify_position(self, ticket, sl, tp) -> ExecutionResult:
        if not self.connected and not self.ensure_connection():
            return ExecutionResult(False, message="broker not connected")
        pos = mt5.positions_get(ticket=ticket)
        if not pos: return ExecutionResult(False, message="position not found")
        req = {"action": mt5.TRADE_ACTION_SLTP, "position": ticket, "symbol": pos[0].symbol,
               "sl": float(sl), "tp": float(tp), "magic": self.magic}
        res = mt5.order_send(req)
        if res is None: return ExecutionResult(False, message=str(mt5.last_error()), request=req)
        ok = res.retcode == mt5.TRADE_RETCODE_DONE
        return ExecutionResult(ok=ok, ticket=ticket, retcode=res.retcode, message=res.comment, request=req)

    def close_position(self, ticket, volume=None) -> ExecutionResult:
        if not self.connected and not self.ensure_connection():
            return ExecutionResult(False, message="broker not connected")
        pos = mt5.positions_get(ticket=ticket)
        if not pos: return ExecutionResult(False, message="position not found")
        p = pos[0]
        tick = mt5.symbol_info_tick(p.symbol)
        side_close = Side.SELL if p.type == 0 else Side.BUY
        price = tick.bid if p.type == 0 else tick.ask
        req = {"action": mt5.TRADE_ACTION_DEAL, "position": ticket, "symbol": p.symbol,
               "volume": float(volume or p.volume),
               "type": mt5.ORDER_TYPE_SELL if p.type == 0 else mt5.ORDER_TYPE_BUY,
               "price": price, "deviation": 20, "magic": self.magic, "comment": "bomeki close",
               "type_filling": self._filling_mode(p.symbol)}
        res = mt5.order_send(req)
        if res is None: return ExecutionResult(False, message=str(mt5.last_error()), request=req)
        ok = res.retcode == mt5.TRADE_RETCODE_DONE
        if ok:
            time.sleep(0.15)
            ok = not any(x.ticket == ticket for x in (mt5.positions_get() or []))
        return ExecutionResult(ok=ok, ticket=ticket, price=price, retcode=res.retcode, message=res.comment, request=req)
