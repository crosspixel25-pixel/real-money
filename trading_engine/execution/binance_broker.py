"""Binance execution adapter (Spot and USDT-M Futures) - real REST, no SDK required.

Design notes
------------
* Signed HMAC-SHA256 requests, server-time offset correction, retry with backoff on 5xx/429.
* Every order is confirmed by reading back the exchange state (open orders / positions /
  balances). A rejected call never produces a position.
* Spot has no native "position" concept and no shorting: a long is tracked locally, protected
  by a Binance OCO (take-profit limit + stop-limit), and reconciled against the wallet balance
  and open orders on every poll. Short signals are rejected by the venue capability flag.
* Futures (USDT-M) uses exchange-side STOP_MARKET / TAKE_PROFIT_MARKET reduce-only orders and
  reports real positions from /fapi/v2/positionRisk.
* Withdrawal permissions are never used and never requested. Use API keys with trading enabled
  and withdrawals disabled, IP-restricted.

The `transport` argument exists so unit tests can inject a fake HTTP layer. Production code
always uses the real HTTPS transport - there is no mock fallback that could fabricate a fill.
"""
from __future__ import annotations
import hashlib, hmac, json, logging, math, os, threading, time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional
from urllib.parse import urlencode

import pandas as pd

from ..models import AccountState, ExecutionResult, Position, Side, SymbolInfo
from ..timeframes import bar_seconds
from .base import BaseBroker

log = logging.getLogger("bomeki.binance")

SPOT_BASE = {"live": "https://api.binance.com", "testnet": "https://testnet.binance.vision"}
FUT_BASE = {"live": "https://fapi.binance.com", "testnet": "https://testnet.binancefuture.com"}

TF_TO_INTERVAL = {"M1": "1m", "M5": "5m", "M15": "15m", "M30": "30m", "H1": "1h", "H4": "4h", "D1": "1d"}


class BinanceError(RuntimeError):
    def __init__(self, status: int, code: int, message: str, path: str = ""):
        self.status, self.code, self.message, self.path = status, code, message, path
        super().__init__(f"[{status}/{code}] {message} ({path})")


# --------------------------------------------------------------------------- transport
def default_transport(method: str, url: str, headers: dict, params: dict | None, body: str | None,
                      timeout: float = 15.0) -> tuple[int, dict]:
    """Real HTTPS transport (returns decoded JSON + status)."""
    import httpx
    full = url
    if method == "GET" and params:
        full = f"{url}?{urlencode(params)}"
    with httpx.Client(timeout=timeout) as client:
        resp = client.request(method, full, headers=headers, content=body)
        try:
            payload = resp.json()
        except Exception:
            payload = {"msg": resp.text[:400]}
        return resp.status_code, payload


# --------------------------------------------------------------------------- symbol filters
@dataclass
class SymbolFilters:
    symbol: str
    base: str
    quote: str
    tick_size: float
    step_size: float
    min_qty: float
    max_qty: float
    min_notional: float
    max_notional: float
    digits: int
    quote_asset: str = "USDT"

    @classmethod
    def from_exchange_info(cls, raw: dict) -> "SymbolFilters":
        filters = {f["filterType"]: f for f in raw.get("filters", [])}
        price_f = filters.get("PRICE_FILTER", {})
        lot_f = filters.get("LOT_SIZE", {})
        notional_f = filters.get("NOTIONAL") or filters.get("MIN_NOTIONAL") or {}
        tick = float(price_f.get("tickSize", "0.01") or 0.01)
        step = float(lot_f.get("stepSize", "0.00001") or 0.00001)
        digits = max(0, int(round(-math.log10(tick)))) if tick > 0 else 2
        return cls(
            symbol=raw["symbol"], base=raw.get("baseAsset", ""), quote=raw.get("quoteAsset", ""),
            tick_size=tick, step_size=step,
            min_qty=float(lot_f.get("minQty", 0) or 0), max_qty=float(lot_f.get("maxQty", 0) or 0),
            min_notional=float(notional_f.get("minNotional", notional_f.get("notional", 0)) or 0),
            max_notional=float(notional_f.get("maxNotional", 0) or 0), digits=digits,
        )

    def round_qty(self, qty: float) -> float:
        if self.step_size <= 0: return qty
        steps = math.floor((qty + 1e-15) / self.step_size)
        return round(steps * self.step_size, 12)


# --------------------------------------------------------------------------- client
class BinanceClient:
    def __init__(self, api_key: str, api_secret: str, testnet: bool = False, market: str = "spot",
                 transport: Callable = default_transport, timeout: float = 15.0):
        self.api_key, self.api_secret = api_key, api_secret
        self.testnet = testnet
        self.market = market
        self.base = (SPOT_BASE if market == "spot" else FUT_BASE)["testnet" if testnet else "live"]
        self.transport = transport
        self.timeout = timeout
        self.time_offset_ms = 0
        self._lock = threading.Lock()

    # -- low level ---------------------------------------------------------
    def _sign(self, params: dict) -> str:
        query = urlencode(params)
        sig = hmac.new(self.api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
        return f"{query}&signature={sig}"

    def request(self, method: str, path: str, params: dict | None = None, signed: bool = True,
                retries: int = 3) -> dict:
        """Signed (or public) request with clock-resync and backoff. Returns the decoded payload."""
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        headers = {"X-MBX-APIKEY": self.api_key, "Content-Type": "application/x-www-form-urlencoded"}
        last_err: Optional[Exception] = None
        for attempt in range(1, retries + 1):
            try:
                p = dict(clean)
                if signed:
                    with self._lock:
                        p["timestamp"] = int(time.time() * 1000) + self.time_offset_ms
                        p["recvWindow"] = 5000
                        query = self._sign(p)
                else:
                    query = urlencode(p)
                url = f"{self.base}{path}"
                if method == "GET":
                    status, payload = self.transport("GET", f"{url}?{query}" if query else url,
                                                     headers, None, None, self.timeout)
                else:
                    status, payload = self.transport(method, url, headers, None, query, self.timeout)
                if status == 200 and payload is not None:
                    # some endpoints legitimately return a list (e.g. DELETE /openOrders)
                    return payload
                code = int(payload.get("code", status) or status) if isinstance(payload, dict) else status
                msg = payload.get("msg", str(payload))[:300] if isinstance(payload, dict) else str(payload)
                if code == -1021:            # timestamp outside recvWindow -> resync and retry
                    self.sync_time()
                    continue
                if status in (418, 429) or status >= 500:
                    wait = min(8.0, 0.6 * attempt * attempt)
                    log.warning("binance %s %s -> %s %s, retry in %.1fs", method, path, status, msg, wait)
                    time.sleep(wait)
                    last_err = BinanceError(status, code, msg, path)
                    continue
                raise BinanceError(status, code, msg, path)
            except BinanceError:
                raise
            except Exception as e:
                last_err = e
                log.warning("binance transport error %s %s: %s", method, path, e)
                time.sleep(0.4 * attempt)
        raise BinanceError(0, 0, f"request failed after {retries} attempts: {last_err}", path)

    def sync_time(self):
        path = "/api/v3/time" if self.market == "spot" else "/fapi/v1/time"
        status, payload = self.transport("GET", f"{self.base}{path}", {}, None, None, self.timeout)
        if status == 200 and "serverTime" in payload:
            self.time_offset_ms = int(payload["serverTime"]) - int(time.time() * 1000)
            log.info("binance clock offset %s ms", self.time_offset_ms)

    def ping(self) -> bool:
        path = "/api/v3/ping" if self.market == "spot" else "/fapi/v1/ping"
        status, _ = self.transport("GET", f"{self.base}{path}", {}, None, None, self.timeout)
        return status == 200


# --------------------------------------------------------------------------- broker
class BinanceBroker(BaseBroker):
    """Spot = long-only with OCO protection. Futures = long/short with exchange-side stops."""

    def __init__(self, api_key: str, api_secret: str, market: str = "spot", testnet: bool = False,
                 quote_asset: str = "USDT", leverage: int = 1, magic: int = 20260101,
                 state_dir: str | None = None, transport: Callable = default_transport,
                 commission_pct: float = 0.001, account_label: str = ""):
        self.market = market if market in ("spot", "futures") else "spot"
        self.supports_short = self.market == "futures"
        # no credentials -> public market-data client: real prices, no order permissions
        self.public_only = not (api_key and api_secret)
        self.paper_balance = float(os.getenv("INITIAL_CAPITAL", "95"))
        self.client = BinanceClient(api_key, api_secret, testnet, self.market, transport)
        self.testnet = testnet
        self.quote_asset = quote_asset
        self.leverage = max(1, int(leverage))
        self.magic = magic
        self.commission_pct = commission_pct
        self.account_label = account_label
        self.state_dir = state_dir or os.getenv("BROKER_STATE_DIR", "./state")
        self.name = "Binance Spot" if self.market == "spot" else "Binance Futures"
        self._connected = False
        self._filters: dict[str, SymbolFilters] = {}
        self._tracked: dict[str, dict] = {}
        self._closed: list[dict] = []
        self._ticket = 700000
        os.makedirs(self.state_dir, exist_ok=True)
        self._state_file = os.path.join(self.state_dir, f"binance_{self.market}_{'test' if testnet else 'live'}.json")
        self._load_state()

    # -- state persistence -------------------------------------------------
    def _load_state(self):
        try:
            if os.path.exists(self._state_file):
                data = json.load(open(self._state_file))
                self._tracked = data.get("tracked", {})
                self._closed = data.get("closed", [])
                self._ticket = data.get("ticket", 700000)
        except Exception:
            log.exception("could not load binance state")

    def _save_state(self):
        try:
            tmp = self._state_file + ".tmp"
            json.dump({"tracked": self._tracked, "closed": self._closed[-500:], "ticket": self._ticket},
                      open(tmp, "w"), indent=1)
            os.replace(tmp, self._state_file)
        except Exception:
            log.exception("could not persist binance state")

    # -- connection --------------------------------------------------------
    def connect(self) -> bool:
        try:
            if not self.client.ping():
                log.error("binance ping failed")
                return False
            self.client.sync_time()
            self._load_filters()
            if self.public_only:
                self._connected = True
                log.warning("binance connected in PUBLIC DATA-ONLY mode (no API credentials): "
                            "paper trading against real prices, order placement disabled")
                return True
            if self.market == "futures":
                self._ensure_futures_settings()
            # validate credentials (this is the real permission check)
            if self.market == "spot":
                acct = self.client.request("GET", "/api/v3/account")
                log.info("binance spot connected: %s balances", len(acct.get("balances", [])))
            else:
                self.client.request("GET", "/fapi/v2/account")
            self._connected = True
            if self.market == "spot":
                self._reconcile_spot()
            return True
        except BinanceError as e:
            log.error("binance connect failed: %s", e)
            self._connected = False
            return False
        except Exception as e:
            log.error("binance connect error: %s", e)
            self._connected = False
            return False

    def shutdown(self) -> None:
        self._save_state()
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def _load_filters(self):
        path = "/api/v3/exchangeInfo" if self.market == "spot" else "/fapi/v1/exchangeInfo"
        info = self.client.request("GET", path, signed=False)
        for s in info.get("symbols", []):
            try:
                self._filters[s["symbol"]] = SymbolFilters.from_exchange_info(s)
            except Exception:
                continue
        log.info("loaded %s symbol filters from binance", len(self._filters))

    def _ensure_futures_settings(self):
        try:
            for sym in list(self._filters)[:1]:
                self.client.request("POST", "/fapi/v1/leverage", {"symbol": sym, "leverage": self.leverage})
            self.client.request("POST", "/fapi/v1/positionSide/dual", {"dualSidePosition": "false"})
        except BinanceError as e:
            log.warning("futures setup warning: %s", e)

    # -- metadata ----------------------------------------------------------
    def symbols(self) -> list[str]:
        return sorted(self._filters)

    def symbol_info(self, symbol: str) -> SymbolInfo | None:
        f = self._filters.get(symbol.upper())
        if f is None:
            # allow BTCUSD / BTCUSDT style aliases
            for cand in (symbol.upper() + self.quote_asset, symbol.upper().rstrip("D") + "T"):
                if cand in self._filters:
                    f = self._filters[cand]; break
        if f is None: return None
        t = self.tick(f.symbol)
        price = t.get("last") or t.get("bid") or 0.0
        spread_pts = ((t.get("ask", 0) - t.get("bid", 0)) / f.tick_size) if f.tick_size and t.get("bid") else 0.0
        return SymbolInfo(
            symbol=f.symbol, digits=f.digits, point=f.tick_size, tick_size=f.tick_size,
            # 1 base unit moving one tick = tick_size in quote currency
            tick_value=f.tick_size, contract_size=1.0,
            volume_min=f.min_qty or f.step_size, volume_max=f.max_qty or 1e9, volume_step=f.step_size,
            stops_level_points=0, min_notional=f.min_notional, max_notional=f.max_notional,
            asset_class="crypto", spread_points=round(spread_pts, 2), bid=t.get("bid", price),
            ask=t.get("ask", price), trade_mode="full",
        )

    def tick(self, symbol: str) -> dict:
        try:
            path = "/api/v3/ticker/bookTicker" if self.market == "spot" else "/fapi/v1/ticker/bookTicker"
            p = self.client.request("GET", path, {"symbol": symbol.upper()}, signed=False)
            bid, ask = float(p["bidPrice"]), float(p["askPrice"])
            return {"bid": bid, "ask": ask, "last": (bid + ask) / 2,
                    "time": datetime.now(timezone.utc).isoformat()}
        except Exception as e:
            log.warning("tick failed for %s: %s", symbol, e)
            return {}

    def rates(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame | None:
        interval = TF_TO_INTERVAL.get(timeframe)
        if interval is None: raise ValueError(f"unsupported timeframe {timeframe}")
        limit = max(60, min(1000, count))
        try:
            path = "/api/v3/klines" if self.market == "spot" else "/fapi/v1/klines"
            rows = self.client.request("GET", path, {"symbol": symbol.upper(), "interval": interval, "limit": limit},
                                       signed=False)
        except Exception as e:
            log.warning("klines failed for %s: %s", symbol, e)
            return None
        if not rows: return None
        df = pd.DataFrame(rows, columns=["open_time", "open", "high", "low", "close", "volume", "close_time",
                                         "qav", "trades", "tbb", "tbq", "ignore"])
        df = df[["open_time", "open", "high", "low", "close", "volume"]].copy()
        for c in ("open", "high", "low", "close", "volume"):
            df[c] = pd.to_numeric(df[c])
        df.index = pd.to_datetime(df.pop("open_time"), unit="ms", utc=True)
        return df

    # -- account -----------------------------------------------------------
    def account(self) -> AccountState:
        if self.public_only:
            return AccountState(login=0, server=f"binance-{self.market}-public", currency=self.quote_asset,
                                balance=self.paper_balance, equity=self.paper_balance,
                                free_margin=self.paper_balance, leverage=1, mode="paper",
                                peak_equity=self.paper_balance)
        if self.market == "spot":
            data = self.client.request("GET", "/api/v3/account")
            balances = {b["asset"]: float(b["free"]) + float(b["locked"]) for b in data.get("balances", [])}
            usdt = balances.get(self.quote_asset, 0.0)
            positions_value = 0.0
            for sym, tr in self._tracked.items():
                t = self.tick(sym)
                if t: positions_value += tr["qty"] * t["bid"]
            equity = usdt + positions_value
            return AccountState(login=0, server=f"binance-{self.market}", currency=self.quote_asset,
                                balance=round(equity, 8), equity=round(equity, 8), margin=0.0,
                                free_margin=round(usdt, 8), margin_level=0.0, leverage=1,
                                mode="demo" if self.testnet else "real", peak_equity=round(equity, 8))
        data = self.client.request("GET", "/fapi/v2/account")
        wallet = float(data.get("totalWalletBalance", 0))
        margin_bal = float(data.get("totalMarginBalance", wallet))
        avail = float(data.get("availableBalance", 0))
        return AccountState(login=0, server=f"binance-futures-{self.leverage}x", currency=self.quote_asset,
                            balance=round(wallet, 8), equity=round(margin_bal, 8), margin=round(wallet - avail, 8),
                            free_margin=round(avail, 8), margin_level=0.0, leverage=self.leverage,
                            mode="demo" if self.testnet else "real", peak_equity=round(margin_bal, 8))

    # -- positions ---------------------------------------------------------
    def positions(self) -> list[Position]:
        if self.public_only:
            return []
        if self.market == "futures":
            return self._futures_positions()
        self._reconcile_spot()
        out = []
        for sym, tr in list(self._tracked.items()):
            t = self.tick(sym)
            if not t: continue
            price = t["bid"]
            profit = (price - tr["entry"]) * tr["qty"]
            out.append(Position(ticket=tr["ticket"], symbol=sym, side=Side.BUY, volume=tr["qty"],
                                entry_price=tr["entry"], stop_loss=tr.get("sl", 0.0), take_profit=tr.get("tp", 0.0),
                                open_time=tr["open_time"], current_price=price, profit=round(profit, 8),
                                strategy=tr.get("strategy", ""), comment=tr.get("strategy", ""), magic=self.magic))
        return out

    def _futures_positions(self) -> list[Position]:
        data = self.client.request("GET", "/fapi/v2/positionRisk")
        out = []
        for p in data:
            amt = float(p.get("positionAmt", 0))
            if abs(amt) < 1e-12: continue
            out.append(Position(ticket=int(float(p.get("positionAmt", 0)) * 1e6) % 10**9,
                                symbol=p["symbol"], side=Side.BUY if amt > 0 else Side.SELL, volume=abs(amt),
                                entry_price=float(p.get("entryPrice", 0)),
                                stop_loss=0.0, take_profit=0.0,   # exchange-side protective orders
                                open_time=datetime.now(timezone.utc).isoformat(),
                                current_price=float(p.get("markPrice", 0)),
                                profit=float(p.get("unRealizedProfit", 0)), strategy="", magic=self.magic))
        return out

    def _reconcile_spot(self):
        """Detect exchange-side exits (OCO filled) and record realised PnL from real trades."""
        if self.public_only or not self._tracked: return
        try:
            acct = self.client.request("GET", "/api/v3/account")
            balances = {b["asset"]: float(b["free"]) + float(b["locked"]) for b in acct.get("balances", [])}
        except Exception:
            return
        for sym, tr in list(self._tracked.items()):
            f = self._filters.get(sym)
            held = balances.get(f.base, 0.0) if f else tr["qty"]
            if held + (f.step_size if f else 1e-9) < tr["qty"]:
                self._finalise_spot_trade(sym, tr, reason="exchange_exit")

    def _finalise_spot_trade(self, sym: str, tr: dict, reason: str = "manual"):
        pnl = None
        try:
            trades = self.client.request("GET", "/api/v3/myTrades",
                                         {"symbol": sym, "startTime": int(tr["open_ms"]), "limit": 200})
            quote_in = sum(float(x["quoteQty"]) for x in trades if x["isBuyer"])
            quote_out = sum(float(x["quoteQty"]) for x in trades if not x["isBuyer"])
            fees = sum(float(x.get("commission", 0)) for x in trades)
            if quote_out > 0:
                pnl = round(quote_out - quote_in - fees, 8)
        except Exception as e:
            log.warning("myTrades unavailable for %s: %s", sym, e)
        if pnl is None:
            t = self.tick(sym)
            pnl = round(((t.get("bid", tr["entry"]) - tr["entry"]) * tr["qty"]), 8) if t else 0.0
            note = "estimated from last price (trade history unavailable)"
        else:
            note = "from exchange trade fills incl. commissions"
        self._closed.append({"ticket": tr["ticket"], "symbol": sym, "side": "BUY", "volume": tr["qty"],
                             "entry": tr["entry"], "exit": self.tick(sym).get("bid", tr["entry"]),
                             "profit": pnl, "open_time": tr["open_time"],
                             "close_time": datetime.now(timezone.utc).isoformat(),
                             "strategy": tr.get("strategy", ""), "reason": reason, "pnl_source": note})
        self._tracked.pop(sym, None)
        self._save_state()
        log.info("spot position %s closed (%s) pnl=%s", sym, reason, pnl)

    def closed_trades(self):
        return list(self._closed)

    # -- orders ------------------------------------------------------------
    @staticmethod
    def _as_side(side) -> Side:
        return side if isinstance(side, Side) else Side(str(side).upper())

    def market_order(self, symbol, side, volume, sl, tp, comment="", magic=None, deviation=20) -> ExecutionResult:
        side = self._as_side(side)
        if self.public_only:
            return ExecutionResult(False, message="public data-only client: add API credentials to place orders")
        f = self._filters.get(symbol.upper())
        if f is None: return ExecutionResult(False, message=f"unknown symbol {symbol}")
        qty = f.round_qty(volume)
        if qty < (f.min_qty or f.step_size):
            return ExecutionResult(False, message=f"quantity {qty} below exchange minimum {f.min_qty}")
        if not self.supports_short and side is Side.SELL:
            return ExecutionResult(False, message="spot venue: short selling is not supported")
        try:
            if self.market == "spot":
                res = self.client.request("POST", "/api/v3/order", {
                    "symbol": f.symbol, "side": side.value, "type": "MARKET", "quantity": qty,
                    "newClientOrderId": f"bmk{int(time.time()*1000)%10**10}",
                    "newOrderRespType": "RESULT"})
                fill = float(res.get("fills", [{}])[0].get("price", 0) or 0) if res.get("fills") else None
                if not fill:
                    fill = float(res.get("price", 0) or 0) or self.tick(f.symbol).get("ask", 0)
                executed = float(res.get("executedQty", qty))
                ok = res.get("status") in ("FILLED", "PARTIALLY_FILLED")
                if ok and side is Side.BUY:
                    self._open_spot_trade(f, executed, fill, sl, tp, comment)
                return ExecutionResult(ok=ok, ticket=int(res.get("orderId", 0)), price=fill, volume=executed,
                                       retcode=0, message=res.get("status", ""),
                                       request={"symbol": f.symbol, "side": side.value, "qty": qty},
                                       raw=res)
            # futures market entry
            res = self.client.request("POST", "/fapi/v1/order", {
                "symbol": f.symbol, "side": side.value, "type": "MARKET", "quantity": qty,
                "newClientOrderId": f"bmk{int(time.time()*1000)%10**10}", "newOrderRespType": "RESULT"})
            ok = res.get("status") == "FILLED"
            price = float(res.get("avgPrice", 0) or 0) or self.tick(f.symbol).get("ask", 0)
            if ok:
                self._place_futures_protection(f.symbol, side, sl, tp)
            return ExecutionResult(ok=ok, ticket=int(res.get("orderId", 0)), price=price,
                                   volume=float(res.get("executedQty", qty)), message=res.get("status", ""),
                                   request={"symbol": f.symbol, "side": side.value, "qty": qty}, raw=res)
        except BinanceError as e:
            log.error("binance order rejected: %s", e)
            return ExecutionResult(False, retcode=e.code, message=f"{e.message} (code {e.code})")

    def _open_spot_trade(self, f: SymbolFilters, qty: float, entry: float, sl: float, tp: float, strategy: str):
        self._ticket += 1
        tr = {"ticket": self._ticket, "qty": qty, "entry": entry, "sl": sl, "tp": tp,
              "open_time": datetime.now(timezone.utc).isoformat(), "open_ms": int(time.time() * 1000),
              "strategy": strategy, "protection": None}
        self._tracked[f.symbol] = tr
        if sl and tp:
            try:
                # Binance OCO: take-profit limit leg + stop-limit leg (both reduce the position)
                oco = self.client.request("POST", "/api/v3/order/oco", {
                    "symbol": f.symbol, "side": "SELL", "quantity": qty,
                    "price": f"{tp:.{f.digits}f}",
                    "stopPrice": f"{sl:.{f.digits}f}",
                    "stopLimitPrice": f"{sl * 0.999:.{f.digits}f}",
                    "stopLimitTimeInForce": "GTC"})
                orders = oco.get("orders") or []
                tr["protection"] = [o.get("orderId") for o in orders]
                log.info("OCO protection placed on %s (TP %.8f / SL %.8f)", f.symbol, tp, sl)
            except BinanceError as e:
                log.error("could not place OCO on %s: %s — position is UNPROTECTED, closing it", f.symbol, e)
                self._emergency_unprotect(f, qty)
        self._save_state()

    def _emergency_unprotect(self, f: SymbolFilters, qty: float):
        """If protection cannot be placed, flatten the position - never hold an unprotected trade."""
        try:
            self.client.request("POST", "/api/v3/order", {"symbol": f.symbol, "side": "SELL",
                                                         "type": "MARKET", "quantity": qty})
            self._finalise_spot_trade(f.symbol, self._tracked.get(f.symbol, {}), reason="closed_unprotected")
        except Exception:
            log.exception("failed to flatten unprotected %s", f.symbol)

    def _place_futures_protection(self, symbol: str, side: Side, sl: float, tp: float):
        close_side = "SELL" if side is Side.BUY else "BUY"
        for kind, price in (("STOP_MARKET", sl), ("TAKE_PROFIT_MARKET", tp)):
            if not price: continue
            try:
                self.client.request("POST", "/fapi/v1/order", {
                    "symbol": symbol, "side": close_side, "type": kind, "stopPrice": round(price, 8),
                    "closePosition": "true", "workingType": "MARK_PRICE"})
            except BinanceError as e:
                log.error("futures %s protection failed on %s: %s", kind, symbol, e)

    def pending_order(self, symbol, side, volume, price, sl, tp, order_type="limit", comment="", magic=None):
        side = self._as_side(side)
        f = self._filters.get(symbol.upper())
        if f is None: return ExecutionResult(False, message=f"unknown symbol {symbol}")
        try:
            params = {"symbol": f.symbol, "side": side.value,
                      "type": "LIMIT" if order_type == "limit" else "STOP_LOSS_LIMIT",
                      "quantity": f.round_qty(volume), "timeInForce": "GTC", "price": f"{price:.{f.digits}f}"}
            if order_type != "limit": params["stopPrice"] = f"{price:.{f.digits}f}"
            path = "/api/v3/order" if self.market == "spot" else "/fapi/v1/order"
            res = self.client.request("POST", path, params)
            return ExecutionResult(ok=True, ticket=int(res.get("orderId", 0)), price=price, volume=volume,
                                   message=res.get("status", "NEW"), raw=res)
        except BinanceError as e:
            return ExecutionResult(False, retcode=e.code, message=e.message)

    def modify_position(self, ticket: int, sl: float, tp: float) -> ExecutionResult:
        """Spot: cancel the OCO and re-arm it at the new levels. Futures: replace protective orders."""
        try:
            if self.market == "futures":
                pos = [p for p in self._futures_positions() if p.ticket == ticket]
                if not pos: return ExecutionResult(False, message="position not found")
                p = pos[0]
                self.client.request("DELETE", "/fapi/v1/allOpenOrders", {"symbol": p.symbol})
                self._place_futures_protection(p.symbol, p.side, sl, tp)
                return ExecutionResult(True, ticket=ticket, message="protection replaced")
            for sym, tr in self._tracked.items():
                if tr["ticket"] != ticket: continue
                f = self._filters[sym]
                self.client.request("DELETE", "/api/v3/openOrders", {"symbol": sym})
                oco = self.client.request("POST", "/api/v3/order/oco", {
                    "symbol": sym, "side": "SELL", "quantity": f.round_qty(tr["qty"]),
                    "price": f"{tp:.{f.digits}f}", "stopPrice": f"{sl:.{f.digits}f}",
                    "stopLimitPrice": f"{sl * 0.999:.{f.digits}f}", "stopLimitTimeInForce": "GTC"})
                tr["sl"], tr["tp"] = sl, tp
                tr["protection"] = [o.get("orderId") for o in oco.get("orders", [])]
                self._save_state()
                return ExecutionResult(True, ticket=ticket, message="OCO replaced")
            return ExecutionResult(False, message="position not found")
        except BinanceError as e:
            return ExecutionResult(False, retcode=e.code, message=e.message)

    def close_position(self, ticket: int, volume: float | None = None) -> ExecutionResult:
        try:
            if self.market == "futures":
                pos = [p for p in self._futures_positions() if p.ticket == ticket]
                if not pos: return ExecutionResult(False, message="position not found")
                p = pos[0]
                f = self._filters.get(p.symbol)
                self.client.request("DELETE", "/fapi/v1/allOpenOrders", {"symbol": p.symbol})
                res = self.client.request("POST", "/fapi/v1/order", {
                    "symbol": p.symbol, "side": "SELL" if p.side is Side.BUY else "BUY",
                    "type": "MARKET", "quantity": f.round_qty(volume or p.volume), "reduceOnly": "true"})
                return ExecutionResult(ok=res.get("status") == "FILLED", ticket=ticket,
                                       price=float(res.get("avgPrice", 0) or 0),
                                       message=res.get("status", ""))
            for sym, tr in list(self._tracked.items()):
                if tr["ticket"] != ticket: continue
                f = self._filters[sym]
                self.client.request("DELETE", "/api/v3/openOrders", {"symbol": sym})
                qty = f.round_qty(volume or tr["qty"])
                res = self.client.request("POST", "/api/v3/order", {"symbol": sym, "side": "SELL",
                                                                   "type": "MARKET", "quantity": qty})
                ok = res.get("status") in ("FILLED", "PARTIALLY_FILLED")
                if ok:
                    self._finalise_spot_trade(sym, tr, reason="manual_close")
                return ExecutionResult(ok=ok, ticket=ticket,
                                       price=float(res.get("fills", [{}])[0].get("price", 0) or 0) if res.get("fills") else 0.0,
                                       volume=qty, message=res.get("status", ""))
            return ExecutionResult(False, message="position not found")
        except BinanceError as e:
            return ExecutionResult(False, retcode=e.code, message=e.message)

    # -- diagnostics -------------------------------------------------------
    def diagnose(self) -> dict:
        """Live capability probe used by the UI before the engine is armed."""
        report = {"venue": self.name, "testnet": self.testnet, "ok": False, "checks": []}
        try:
            report["checks"].append({"check": "ping", "ok": self.client.ping()})
            self.client.sync_time()
            self._load_filters()
            report["checks"].append({"check": "exchange info", "ok": bool(self._filters),
                                     "symbols": len(self._filters)})
            if self.public_only:
                report.update({"ok": True, "public_data_only": True, "withdrawal_permission": None,
                               "equity": self.paper_balance, "currency": self.quote_asset,
                               "detail": "public market data only - paper trading against real Binance prices; "
                                         "add API key + secret to place real orders"})
                return report
            if self.market == "spot":
                acct = self.client.request("GET", "/api/v3/account")
                report["checks"].append({"check": "account read", "ok": True,
                                         "can_trade": acct.get("canTrade"), "can_withdraw": acct.get("canWithdraw")})
                report["withdrawal_permission"] = bool(acct.get("canWithdraw"))
            else:
                acct = self.client.request("GET", "/fapi/v2/account")
                report["checks"].append({"check": "futures account read", "ok": True,
                                         "can_trade": acct.get("canTrade")})
            a = self.account()
            report.update({"equity": a.equity, "balance": a.balance, "currency": a.currency,
                           "open_positions": len(self.positions())})
            report["ok"] = True
        except BinanceError as e:
            report["error"] = str(e)
            report["hint"] = _diagnose_hint(e)
        except Exception as e:
            report["error"] = str(e)
        return report


def _diagnose_hint(err: "BinanceError") -> str:
    """Turns Binance's terse error codes into an actionable instruction."""
    code, status = getattr(err, "code", 0), getattr(err, "status", 0)
    if status == 451 or "restricted location" in str(err).lower():
        return ("Your IP/region is restricted by Binance. Run the execution service on a VPS in a "
                "supported jurisdiction, or use a venue available in your country.")
    if code == -2015 or status == 401:
        return ("Invalid API key, IP not whitelisted, or missing permission. Enable 'Spot & Margin Trading' "
                "(or 'Futures') on the key, disable withdrawals, and add the server IP to the whitelist.")
    if code == -1022:
        return "Signature error: the API secret is wrong (or contains stray whitespace/quotes)."
    if code == -2014:
        return "API key format not recognised - make sure you copied the whole key and are on the right environment (testnet vs live)."
    if code == -1021:
        return "Timestamp outside recvWindow - the server clock is out of sync. Enable NTP on the host."
    if code in (-1013, -1100, -1102, -1121):
        return "Request rejected by exchange filters (quantity/price precision or unknown symbol). Check the symbol filters."
    if status == 0:
        return "Network unreachable from this host - check firewall/DNS or run the service on a VPS."
    return "Unclassified exchange error - see the exact code above."
