"""Paper broker: wraps a REAL data feed (MT5 or offline) and simulates fills with spread,
slippage and commission. Never sends anything to the broker."""
from __future__ import annotations
from ..models import AccountState, ExecutionResult, Position, Side, SymbolInfo
from ..timeframes import bar_seconds
from .base import BaseBroker


class PaperBroker(BaseBroker):
    name = "paper"

    def __init__(self, feed: BaseBroker, balance: float = 100.0, slippage_points: float = 2.0,
                 commission_per_lot: float = 7.0):
        self.feed = feed
        self.supports_short = getattr(feed, "supports_short", True)
        # paper account must inherit the venue's real leverage so margin checks stay honest
        self.leverage = max(1, int(getattr(feed, "leverage", 500))); self._balance = balance; self._equity = balance
        self.slippage_points = slippage_points; self.commission_per_lot = commission_per_lot
        self._positions: list[Position] = []; self._ticket = 500000
        self._closed: list[dict] = []

    def connect(self): return self.feed.connect()
    def shutdown(self): self.feed.shutdown()
    @property
    def connected(self): return self.feed.connected
    def symbols(self): return self.feed.symbols()
    def symbol_info(self, symbol): return self.feed.symbol_info(symbol)
    def tick(self, symbol): return self.feed.tick(symbol)
    def rates(self, symbol, timeframe, count=300): return self.feed.rates(symbol, timeframe, count)

    def set_balance(self, balance: float) -> dict:
        """Reset practice capital. Simulated money only — risk per trade stays a fixed % of equity,
        so a bigger practice balance never increases the risk taken on any single trade."""
        if balance <= 0:
            raise ValueError("balance must be positive")
        before = round(self._balance, 2)
        self._balance = float(balance)
        self._equity = self._balance + sum(p.profit for p in self._positions)
        return {"balance_before": before, "balance_after": round(self._balance, 2),
                "note": "practice money only; risk per trade is unchanged"}

    def account(self) -> AccountState:
        floating = 0.0
        for p in self._positions:
            self._mark(p); floating += p.profit
        self._equity = self._balance + floating
        return AccountState(login=0, server="PAPER", balance=round(self._balance, 2),
                            equity=round(self._equity, 2), free_margin=round(self._equity, 2),
                            leverage=self.leverage, mode="paper",
                            peak_equity=round(max(self._equity, self._balance), 2))

    def _mark(self, pos: Position):
        info = self.symbol_info(pos.symbol)
        if info is None: return
        t = self.tick(pos.symbol)
        price = t.get("bid" if pos.side is Side.BUY else "ask", pos.entry_price)
        pos.current_price = price
        direction = 1 if pos.side is Side.BUY else -1
        ticks = (price - pos.entry_price) * direction / info.tick_size
        pos.profit = round(ticks * info.tick_value * pos.volume, 2)

    def positions(self):
        for p in self._positions: self._mark(p)
        return list(self._positions)

    def market_order(self, symbol, side, volume, sl, tp, comment="", magic=20260101, deviation=20):
        info = self.symbol_info(symbol)
        if info is None: return ExecutionResult(False, message=f"symbol {symbol} unavailable")
        t = self.tick(symbol)
        if not t: return ExecutionResult(False, message="no tick available")
        base = t["ask"] if side is Side.BUY else t["bid"]
        fill = round(base + self.slippage_points * info.point * (1 if side is Side.BUY else -1), info.digits)
        fee = self.commission_per_lot * volume
        self._balance -= fee
        self._ticket += 1
        pos = Position(ticket=self._ticket, symbol=symbol, side=side, volume=volume, entry_price=fill,
                       stop_loss=sl, take_profit=tp, open_time=__import__("pandas").Timestamp.utcnow().isoformat(),
                       current_price=fill, strategy=comment, comment=comment, magic=magic)
        self._positions.append(pos)
        return ExecutionResult(True, ticket=pos.ticket, price=fill, volume=volume, retcode=10009,
                               message=f"paper fill (commission {fee:.2f})")

    def pending_order(self, *a, **k):
        return ExecutionResult(False, message="pending orders not supported in paper mode")

    def modify_position(self, ticket, sl, tp):
        for p in self._positions:
            if p.ticket == ticket:
                p.stop_loss, p.take_profit = sl, tp
                return ExecutionResult(True, ticket=ticket, message="modified")
        return ExecutionResult(False, message="position not found")

    def close_position(self, ticket, volume=None):
        for i, p in enumerate(self._positions):
            if p.ticket == ticket:
                self._mark(p)
                fee = self.commission_per_lot * p.volume
                pnl = (p.profit or 0.0) - fee
                self._balance += pnl
                rec = {"ticket": ticket, "symbol": p.symbol, "side": p.side.value, "volume": p.volume,
                       "entry": p.entry_price, "exit": p.current_price, "profit": round(pnl, 2),
                       "open_time": p.open_time, "close_time": __import__("pandas").Timestamp.utcnow().isoformat(),
                       "strategy": p.strategy, "reason": "manual/auto close"}
                self._closed.append(rec); self._positions.pop(i)
                return ExecutionResult(True, ticket=ticket, price=p.current_price, volume=p.volume, message="closed")
        return ExecutionResult(False, message="position not found")

    def closed_trades(self): return list(self._closed)

    def check_sl_tp(self):
        """Simulate protective exits against the current tick. Returns closed trade records."""
        closed = []
        for p in list(self._positions):
            t = self.tick(p.symbol)
            if not t: continue
            price = t.get("bid" if p.side is Side.BUY else "ask")
            hit_sl = (p.side is Side.BUY and p.stop_loss and price <= p.stop_loss) or \
                     (p.side is Side.SELL and p.stop_loss and price >= p.stop_loss)
            hit_tp = (p.side is Side.BUY and p.take_profit and price >= p.take_profit) or \
                     (p.side is Side.SELL and p.take_profit and price <= p.take_profit)
            if hit_sl or hit_tp:
                res = self.close_position(p.ticket)
                if res.ok: closed.append(self._closed[-1])
        return closed
