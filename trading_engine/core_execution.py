"""Execution of the CORE allocator against a real broker interface (paper or live).

The intraday engine reacts to every bar. The core allocator must not: it decides once a month.
So it gets its own execution path instead of being shoe-horned into the signal loop.

What happens when ``rebalance()`` runs
--------------------------------------
1. Build a daily close panel — from the broker when it can serve enough history, otherwise from
   the bundled archive, and say which one was used.
2. Ask the allocator what the target portfolio is (trend filter → momentum rank → inverse-vol
   weights → volatility-target scaling).
3. Value the current book to get the weights actually held.
4. Diff, refuse any order below the venue minimum instead of raising risk to clear it, estimate
   the cost, and — unless this is a dry run — send the orders.

Long-only: sells only ever reduce an existing position, and total invested weight can never
exceed 100% of equity because the volatility target caps it before sizing.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

import pandas as pd

from .core_system import CORE_CONFIG, MIN_NOTIONAL_USD, latest_allocation, load_panel, plan_orders
from .models import Side

log = logging.getLogger("bomeki.core")


@dataclass
class CoreResult:
    ok: bool
    as_of: str
    data_source: str
    equity: float
    allocation: dict
    plan: dict
    executed: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    dry_run: bool = True

    def summary(self) -> str:
        n = len(self.plan.get("orders", []))
        if not n:
            return "Portfolio already matches the target — no orders needed."
        verb = "would send" if self.dry_run else "sent"
        return (f"{verb} {n} order(s) worth ${self.plan['est_cost_usd']:.2f} in estimated cost "
                f"({self.plan['est_cost_pct_equity']:.3f}% of equity).")


class CoreRebalancer:
    """Monthly portfolio rebalance for the long-only core allocator."""

    def __init__(self, broker, cfg=CORE_CONFIG, min_notional: float = MIN_NOTIONAL_USD,
                 universe: tuple[str, ...] | None = None):
        self.broker = broker
        self.cfg = cfg
        self.min_notional = min_notional
        self.universe = universe

    # ------------------------------------------------------------------ data
    def panel(self, bars: int = 420) -> tuple[pd.DataFrame, str]:
        """Live daily closes from the broker when it can serve them, else the bundled archive."""
        symbols = self.universe or tuple(load_panel().columns)
        available = set(self.broker.symbols() or [])
        missing = [s for s in symbols if available and s not in available]
        if missing:
            return load_panel(), f"bundled archive ({len(missing)} symbol(s) not on this venue)"
        series = {}
        for sym in symbols:
            try:
                df = self.broker.rates(sym, "1d", bars)
            except Exception:
                df = None
            if df is None or len(df) < self.cfg.trend_sma + 5:
                return load_panel(), "bundled archive (broker did not return enough daily history)"
            series[sym] = df["close"]
        if not series:
            return load_panel(), "bundled archive (no symbols)"
        panel = pd.DataFrame(series).dropna(how="all").ffill()
        return panel, "broker daily bars"

    def current_weights(self, equity: float) -> dict[str, float]:
        if equity <= 0:
            return {}
        weights: dict[str, float] = {}
        for pos in self.broker.positions() or []:
            try:
                price = float(self.broker.tick(pos.symbol).get("bid") or pos.entry_price)
            except Exception:
                price = float(pos.price_open)
            value = abs(float(pos.volume)) * price
            weights[pos.symbol] = weights.get(pos.symbol, 0.0) + value / equity
        return weights

    # ------------------------------------------------------------------ run
    def rebalance(self, dry_run: bool = True) -> CoreResult:
        acct = self.broker.account()
        equity = float(acct.equity)
        panel, source = self.panel()
        allocation = latest_allocation(panel=panel, cfg=self.cfg)
        current = self.current_weights(equity)
        plan = plan_orders(equity, current, allocation, min_notional=self.min_notional,
                           cost_bps_round_trip=self.cfg.cost_bps_round_trip)
        res = CoreResult(ok=True, as_of=allocation["as_of"], data_source=source, equity=equity,
                         allocation=allocation, plan=plan, dry_run=dry_run)
        if dry_run:
            log.info("core dry run: %s", res.summary())
            return res

        # sells first so the cash is available for the buys
        for order in sorted(plan["orders"], key=lambda o: 0 if o["side"] == "SELL" else 1):
            sym = order["symbol"]
            try:
                info = self.broker.symbol_info(sym)
                if info is None:
                    res.errors.append(f"{sym}: no symbol specification, order skipped")
                    continue
                if order["side"] == "SELL":
                    target_value = max(0.0, order["weight_to_pct"] / 100.0 * equity)
                    for pos in self.broker.positions():
                        if pos.symbol != sym:
                            continue
                        price = float(self.broker.tick(sym).get("bid") or pos.price_open)
                        held = abs(float(pos.volume)) * price
                        to_close = min(held, held - target_value)
                        if to_close <= 0:
                            continue
                        volume = round(to_close / price, 8)
                        if volume <= 0:
                            continue
                        if pos.volume and volume >= pos.volume:
                            out = self.broker.close_position(pos.ticket)
                        else:
                            out = self.broker.close_position(pos.ticket, volume)
                        res.executed.append({"symbol": sym, "side": "SELL", "volume": volume,
                                             "ok": getattr(out, "ok", False),
                                             "message": getattr(out, "message", "")})
                else:
                    volume = float(order["qty"])
                    min_vol = float(getattr(info, "volume_min", 0) or 0)
                    if min_vol > 0 and volume < min_vol:
                        res.errors.append(
                            f"{sym}: volume {volume:.8f} below venue minimum {min_vol} — "
                            "skipped rather than increasing risk")
                        continue
                    min_notional = float(getattr(info, "min_notional", 0) or 0)
                    if min_notional > 0 and volume * float(order["price"]) < min_notional:
                        res.errors.append(
                            f"{sym}: notional ${volume * float(order['price']):.2f} below venue "
                            f"minimum ${min_notional:.2f} — skipped rather than increasing risk")
                        continue
                    out = self.broker.market_order(sym, Side.BUY, volume, 0.0, 0.0,
                                                   comment="core-rebalance")
                    res.executed.append({"symbol": sym, "side": "BUY", "volume": volume,
                                         "ok": getattr(out, "ok", False),
                                         "message": getattr(out, "message", "")})
            except Exception as e:  # a single bad symbol must not abort the whole rebalance
                res.errors.append(f"{sym}: {e}")
                log.exception("core order failed for %s", sym)
        res.ok = not res.errors
        return res
