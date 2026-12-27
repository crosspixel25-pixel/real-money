"""Deterministic synthetic market feed for OFFLINE DEVELOPMENT AND UNIT TESTS ONLY.

This is *not* broker data. It is never used in LIVE mode, it is reported to the API as
`source="synthetic"`, and the dashboard renders a permanent SIMULATED DATA banner whenever
it is active. Its purpose is letting the paper-trading path, strategies and dashboard run
on a machine that has no MetaTrader 5 terminal (Linux/macOS/CI).
"""
from __future__ import annotations
import hashlib, math, time
import numpy as np, pandas as pd
from ..models import AccountState, ExecutionResult, Position, Side, SymbolInfo
from ..timeframes import bar_seconds
from .base import BaseBroker

_WALK_CACHE: dict = {}

# symbol: (anchor price, per-15m-bar sigma, digits) - calibrated to realistic retail-market ranges
DEFAULT_SPECS = {
    "EURUSD": (1.0850, 0.00045, 5), "GBPUSD": (1.2680, 0.00055, 5), "USDJPY": (151.20, 0.060, 3),
    "XAUUSD": (2350.0, 1.60, 2), "XAGUSD": (28.50, 0.035, 3), "BTCUSD": (96000.0, 170.0, 1),
    "ETHUSD": (3400.0, 11.0, 2), "US30": (39800.0, 32.0, 1), "NAS100": (18200.0, 26.0, 1),
    "SPX500": (5250.0, 8.0, 1),
}
CLASS = {"EURUSD":"forex","GBPUSD":"forex","USDJPY":"forex","XAUUSD":"metal","XAGUSD":"metal",
         "BTCUSD":"crypto","ETHUSD":"crypto","US30":"index","NAS100":"index","SPX500":"index"}


def _seed(symbol: str) -> int:
    return int(hashlib.sha256(symbol.encode()).hexdigest()[:8], 16)


class OfflineFeed(BaseBroker):
    name = "synthetic-offline"

    def __init__(self, balance: float = 100.0, symbols=None, seed: int = 7,
                 cent_account: bool = True):
        self._balance = balance; self._equity = balance
        self.symbols_available = list(symbols or DEFAULT_SPECS.keys())
        self.seed = seed
        self._positions: list[Position] = []
        self._ticket = 1000
        self._closed: list[dict] = []
        self._connected = False
        self._last_prices: dict[str, float] = {}

    # ---- connection ----
    def connect(self) -> bool: self._connected = True; return True
    def shutdown(self) -> None: self._connected = False
    @property
    def connected(self) -> bool: return self._connected
    def symbols(self): return list(self.symbols_available)

    # ---- specs ----
    def _spec(self, symbol: str):
        base, vol, digits = DEFAULT_SPECS.get(symbol, (100.0, 0.05, 2))
        spread_pts = {"forex": 12, "metal": 22, "crypto": 180, "index": 150}.get(CLASS.get(symbol,"forex"), 20)
        point = 10 ** (-digits)
        return base, vol, digits, point, spread_pts

    def symbol_info(self, symbol: str) -> SymbolInfo | None:
        if symbol not in self.symbols_available: return None
        base, vol, digits, point, spread_pts = self._spec(symbol)
        cls = CLASS.get(symbol, "forex")
        contract = 100000 if cls == "forex" else (100 if cls in ("metal","crypto") else 1)
        # account-currency value of one tick per 1.0 lot (USD-quoted approximation)
        tick_value = {"forex": 1.0, "metal": 1.0, "crypto": 1.0, "index": 1.0}.get(cls, 1.0)
        price = self._price(symbol)
        half = spread_pts * point / 2
        return SymbolInfo(symbol=symbol, digits=digits, point=point, tick_size=point, tick_value=tick_value,
                          contract_size=contract, volume_min=0.001, volume_max=50.0, volume_step=0.001,
                          stops_level_points=10, asset_class=cls, spread_points=spread_pts,
                          bid=price-half, ask=price+half)

    # ---- deterministic continuous price process -------------------------------
    # One price function drives ticks AND candles, so SL/TP levels always agree with quotes.
    _GRID = 20000  # minutes per block

    def _block_walk(self, symbol: str, block: int) -> np.ndarray:
        """Cumulative minute-level walk for one block, seeded deterministically."""
        key = (symbol, block)
        cached = _WALK_CACHE.get(key)
        if cached is not None:
            return cached
        base, vol, digits, point, _ = self._spec(symbol)
        rng = np.random.default_rng(_seed(symbol) * 7919 + block + self.seed)
        per_min = vol / 3.87  # sigma per minute (15m sigma / sqrt(15))
        steps = rng.normal(0, per_min, self._GRID)
        # slow regimes so trends and ranges both appear, then detrend so price stays near the anchor
        phase = (_seed(symbol) % 360) + block * 0.7
        tt = np.arange(self._GRID)
        regime = np.sin(tt / 900.0 + phase) * per_min * 0.12 + np.sin(tt / 260.0 + phase * 1.3) * per_min * 0.05
        raw = pd.Series(np.cumsum(steps + regime))
        walk = (raw - raw.ewm(halflife=1200).mean()).to_numpy()
        _WALK_CACHE[key] = walk
        if len(_WALK_CACHE) > 64: _WALK_CACHE.pop(next(iter(_WALK_CACHE)))
        return walk

    def _price_at(self, symbol: str, ts: pd.Timestamp) -> float:
        base, vol, digits, point, _ = self._spec(symbol)
        minutes = int(ts.timestamp() // 60)
        block = minutes // self._GRID
        offset = minutes % self._GRID
        walk = self._block_walk(symbol, block)
        return round(base + float(walk[offset]), digits)

    def _price(self, symbol: str) -> float:
        return self._price_at(symbol, pd.Timestamp.utcnow())

    def tick(self, symbol: str) -> dict:
        info = self.symbol_info(symbol)
        if not info: return {}
        return {"bid": info.bid, "ask": info.ask, "last": (info.bid + info.ask) / 2,
                "time": pd.Timestamp.utcnow().isoformat()}

    def rates(self, symbol: str, timeframe: str, count: int = 300) -> pd.DataFrame | None:
        if symbol not in self.symbols_available: return None
        base, vol, digits, point, _ = self._spec(symbol)
        secs = bar_seconds(timeframe)
        n = max(count, 210)
        now = pd.Timestamp.utcnow().floor("min")
        ends = [now - pd.Timedelta(seconds=secs * k) for k in range(n)][::-1]
        closes = np.array([self._price_at(symbol, ts) for ts in ends], dtype=float)
        opens = np.concatenate([[self._price_at(symbol, ends[0] - pd.Timedelta(seconds=secs))], closes[:-1]])
        rng = np.random.default_rng(_seed(symbol) + secs)
        wick = np.abs(rng.normal(0, vol * 0.35, n))
        high = np.round(np.maximum(opens, closes) + wick, digits)
        low = np.round(np.minimum(opens, closes) - wick, digits)
        return pd.DataFrame({"open": opens, "high": high, "low": low, "close": closes,
                             "volume": rng.integers(40, 500, n)}, index=pd.DatetimeIndex(ends, tz="UTC"))

    # ---- account ----
    def account(self) -> AccountState:
        floating = 0.0
        for p in self._positions:
            info = self.symbol_info(p.symbol)
            price = info.bid if p.side is Side.BUY else info.ask
            p.current_price = price
            p.profit = self._pnl(p, price)
            floating += p.profit
        self._equity = self._balance + floating
        return AccountState(login=99900001, server="SYNTHETIC-PAPER", currency="USD",
                            balance=round(self._balance, 2), equity=round(self._equity, 2),
                            margin=0.0, free_margin=round(self._equity, 2),
                            margin_level=0.0, leverage=500, mode="paper")

    def _pnl(self, pos: Position, price: float) -> float:
        info = self.symbol_info(pos.symbol)
        direction = 1 if pos.side is Side.BUY else -1
        ticks = (price - pos.entry_price) * direction / info.tick_size
        return round(ticks * info.tick_value * pos.volume, 2)

    # ---- trading ----
    def positions(self) -> list[Position]:
        self.account()
        return list(self._positions)

    def market_order(self, symbol, side, volume, sl, tp, comment="", magic=20260101, deviation=20) -> ExecutionResult:
        info = self.symbol_info(symbol)
        if info is None: return ExecutionResult(False, message=f"symbol {symbol} unavailable")
        price = info.ask if side is Side.BUY else info.bid
        slipped = (info.point * deviation * 0.1) * (1 if side is Side.BUY else -1)
        fill = round(price + slipped, info.digits)
        self._ticket += 1
        pos = Position(ticket=self._ticket, symbol=symbol, side=side, volume=volume, entry_price=fill,
                       stop_loss=sl, take_profit=tp, open_time=pd.Timestamp.utcnow().isoformat(),
                       current_price=fill, strategy=comment, comment=comment, magic=magic)
        self._positions.append(pos)
        return ExecutionResult(True, ticket=pos.ticket, price=fill, volume=volume, retcode=10009,
                               message="paper fill", request={"symbol":symbol,"side":side.value,"volume":volume})

    def pending_order(self, symbol, side, volume, price, sl, tp, order_type="limit", comment="", magic=20260101):
        return ExecutionResult(False, message="pending orders are not modelled by the offline feed")

    def modify_position(self, ticket, sl, tp) -> ExecutionResult:
        for p in self._positions:
            if p.ticket == ticket:
                p.stop_loss, p.take_profit = sl, tp
                return ExecutionResult(True, ticket=ticket, message="modified")
        return ExecutionResult(False, message="position not found")

    def close_position(self, ticket, volume=None) -> ExecutionResult:
        for i, p in enumerate(self._positions):
            if p.ticket == ticket:
                info = self.symbol_info(p.symbol)
                price = info.bid if p.side is Side.BUY else info.ask
                pnl = self._pnl(p, price)
                self._balance += pnl
                self._closed.append({"ticket": ticket, "symbol": p.symbol, "side": p.side.value,
                                     "volume": p.volume, "entry": p.entry_price, "exit": price,
                                     "profit": pnl, "open_time": p.open_time,
                                     "close_time": pd.Timestamp.utcnow().isoformat(), "strategy": p.strategy})
                self._positions.pop(i)
                return ExecutionResult(True, ticket=ticket, price=price, volume=p.volume, message="closed")
        return ExecutionResult(False, message="position not found")

    def closed_trades(self): return list(self._closed)
