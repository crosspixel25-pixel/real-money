"""A stateful fake Binance exchange used ONLY by the test suite.

It speaks the same REST shapes as the real API so the adapter's payload building,
signing, order flow and reconciliation can be exercised without network access.
Production code never imports this module.
"""
from __future__ import annotations
import json, time


class FakeBinanceExchange:
    def __init__(self, balances=None, bid=96000.0, ask=96001.0, tick=0.01, step=0.00001,
                 min_notional=5.0, can_withdraw=False, fail_order=None, fail_oco=None):
        self.balances = balances or {"USDT": 95.0}
        self.bid, self.ask = bid, ask
        self.tick, self.step, self.min_notional = tick, step, min_notional
        self.can_withdraw = can_withdraw
        self.fail_order = fail_order
        self.fail_oco = fail_oco
        self.orders: list[dict] = []
        self.oco: list[dict] = []
        self.trades: list[dict] = []
        self._oid = 1000
        self.calls: list[tuple] = []
        self.time_offset = 0
        self.klines_calls = 0

    # -- transport signature used by BinanceClient -------------------------
    def __call__(self, method, url, headers, params, body, timeout):
        path = url.split("binance.vision")[-1].split("binance.com")[-1].split("?")[0]
        query = body or (url.split("?")[1] if "?" in url else "")
        self.calls.append((method, path, query))
        if path.endswith("/ping"): return 200, {}
        if path.endswith("/time"): return 200, {"serverTime": int(time.time() * 1000) + self.time_offset}
        if path.endswith("/exchangeInfo"):
            return 200, {"symbols": [{
                "symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
                "filters": [{"filterType": "PRICE_FILTER", "tickSize": f"{self.tick}"},
                            {"filterType": "LOT_SIZE", "stepSize": f"{self.step}", "minQty": f"{self.step}",
                             "maxQty": "9000"},
                            {"filterType": "NOTIONAL", "minNotional": f"{self.min_notional}"}]}]}
        if "ticker/bookTicker" in path:
            return 200, {"bidPrice": f"{self.bid:.8f}", "askPrice": f"{self.ask:.8f}"}
        if "klines" in path:
            # deterministic trending series (400 bars) so strategies have structure to find
            now = int(time.time() * 1000)
            import math
            self.klines_calls += 1
            shift = self.klines_calls * 1.0        # each poll advances the market by one bar
            rows = []
            for i in range(400, 0, -1):
                drift = math.sin((i - shift) / 21.0) * 260.0 + (400 - i) * 1.6
                c = 95000.0 + drift
                rows.append([now - i * 900000, f"{c-40:.2f}", f"{c+90:.2f}", f"{c-120:.2f}", f"{c:.2f}",
                             "12.5", now, "0", 10, "0", "0", "0"])
            limit = 500
            if "limit=" in query:
                try: limit = int(query.split("limit=")[1].split("&")[0])
                except Exception: limit = 500
            return 200, rows[-limit:]
        if path.endswith("/account"):
            return 200, {"canTrade": True, "canWithdraw": self.can_withdraw,
                         "balances": [{"asset": k, "free": f"{v}", "locked": "0"} for k, v in self.balances.items()]}
        if path.endswith("/myTrades"):
            return 200, self.trades
        if path.endswith("/openOrders"):
            return 200, self.oco
        if method == "DELETE":
            self.oco = []
            return 200, {}
        if path.endswith("/order/oco"):
            if self.fail_oco: return 400, {"code": -2010, "msg": self.fail_oco}
            if self.fail_order: return 400, {"code": -2010, "msg": self.fail_order}
            self._oid += 2
            ids = [{"orderId": self._oid}, {"orderId": self._oid + 1}]
            self.oco = ids
            return 200, {"orderListId": self._oid + 5, "orders": ids}
        if path.endswith("/order"):
            if self.fail_order: return 400, {"code": -2010, "msg": self.fail_order}
            self._oid += 1
            side = "BUY" if "side=BUY" in query else "SELL"
            qty = float(query.split("quantity=")[1].split("&")[0]) if "quantity=" in query else 0.0
            price = self.ask if side == "BUY" else self.bid
            base = "BTC"
            quote = "USDT"
            if side == "BUY":
                self.balances[base] = self.balances.get(base, 0) + qty
                self.balances[quote] -= qty * price
                self.trades.append({"isBuyer": True, "quoteQty": f"{qty*price}", "commission": f"{qty*price*0.001}"})
            else:
                self.balances[base] = max(0.0, self.balances.get(base, 0) - qty)
                self.balances[quote] = self.balances.get(quote, 0) + qty * price
                self.trades.append({"isBuyer": False, "quoteQty": f"{qty*price}", "commission": f"{qty*price*0.001}"})
            self.orders.append({"orderId": self._oid, "side": side, "qty": qty, "price": price})
            return 200, {"orderId": self._oid, "status": "FILLED", "executedQty": f"{qty}",
                         "fills": [{"price": f"{price:.2f}"}], "avgPrice": f"{price:.2f}"}
        return 200, {}
