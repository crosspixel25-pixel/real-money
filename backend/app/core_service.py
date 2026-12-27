"""Service layer for the CORE strategy: allocation, order preview, and gated execution.

Kept separate from ``engine_service`` so the intraday engine keeps its own lifecycle while the
monthly allocator gets the cadence it actually needs. Nothing here bypasses the safety rules:
``rebalance`` is dry-run unless the caller explicitly asks to place orders, paper accounts are the
default, and a live account additionally requires the engine's live authorization phrase to have
been accepted.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from trading_engine.core_execution import CoreRebalancer
from trading_engine.core_system import (CORE_CONFIG, equity_curve, evidence, latest_allocation,
                                        plan_orders, strategy_registry)

log = logging.getLogger("bomeki.core.service")


class CoreService:
    def __init__(self, engine_service):
        self.svc = engine_service

    # ------------------------------------------------------------------ read-only
    def allocation(self) -> dict:
        return latest_allocation(cfg=CORE_CONFIG)

    def broker(self):
        engine = self.svc._engine
        if engine is None:
            self.svc.ensure_started()
            engine = self.svc._engine
        return getattr(engine, "broker", None)

    def live_authorized(self) -> bool:
        engine = self.svc._engine
        return bool(getattr(engine, "live_authorized", False))

    def orders(self, equity: float | None = None) -> dict:
        alloc = self.allocation()
        broker = self.broker()
        if equity is None:
            try:
                equity = float(broker.account().equity) if broker else 1000.0
            except Exception:
                equity = 1000.0
        current = {}
        if broker is not None:
            try:
                current = CoreRebalancer(broker).current_weights(equity)
            except Exception:
                log.exception("could not value current book")
        plan = plan_orders(equity, current, alloc,
                           cost_bps_round_trip=CORE_CONFIG.cost_bps_round_trip)
        return {"as_of": alloc["as_of"], "equity_usd": round(equity, 2),
                "current_weights": {k: round(v * 100, 2) for k, v in current.items()},
                "target_weights": {p["symbol"]: p["weight_pct"] for p in alloc["positions"] if p["in_target"]},
                **plan}

    def curve(self, start: str = "2018-01-01", cost_bps: float = 20.0) -> list[dict]:
        return equity_curve(start, cost_bps)

    def reference(self) -> dict:
        return {"evidence": evidence(), "strategies": strategy_registry(),
                "config": {"top_k": CORE_CONFIG.top_k, "momentum_days": CORE_CONFIG.momentum_days,
                           "trend_sma": CORE_CONFIG.trend_sma,
                           "vol_target_annual_pct": CORE_CONFIG.vol_target_annual * 100,
                           "rebalance_days": CORE_CONFIG.rebalance_days,
                           "cost_bps_round_trip": CORE_CONFIG.cost_bps_round_trip}}

    # ------------------------------------------------------------------ execution
    def rebalance(self, dry_run: bool = True) -> dict:
        broker = self.broker()
        if broker is None:
            return {"ok": False, "error": "engine is not started, so there is no broker to trade on"}
        acct = broker.account()
        mode = (getattr(acct, "mode", "paper") or "paper").lower()
        if mode == "live" and not self.live_authorized():
            return {"ok": False, "error": ("live account but the engine is not live-authorized; "
                                           "type the confirmation phrase on the Live tab first"),
                    "mode": mode}
        res = CoreRebalancer(broker).rebalance(dry_run=dry_run)
        payload = {"ok": res.ok, "dry_run": res.dry_run, "as_of": res.as_of,
                   "data_source": res.data_source, "equity": round(res.equity, 2),
                   "summary": res.summary(), "plan": res.plan, "executed": res.executed,
                   "errors": res.errors, "mode": mode,
                   "allocation": {"invested_pct": res.allocation["invested_pct"],
                                  "cash_pct": res.allocation["cash_pct"],
                                  "vol_scale": res.allocation["vol_scale"],
                                  "positions": [p for p in res.allocation["positions"] if p["in_target"]]}}
        if not dry_run:
            self._record(payload)
        return payload

    def _record(self, payload: dict) -> None:
        """Persist what actually happened — an order that ran must leave a trace."""
        stamp = datetime.now(timezone.utc).isoformat()
        try:
            for o in payload["executed"]:
                self.svc._persist("order", {
                    "ticket": 0, "symbol": o["symbol"], "side": o["side"],
                    "volume": o.get("volume", 0), "price": 0.0, "ok": o.get("ok", False),
                    "message": o.get("message", ""), "strategy": "core",
                })
            self.svc._log("info" if payload["ok"] else "warning", "core",
                          f"core rebalance @ {payload['as_of']}: {payload['summary']}",
                          {"executed": len(payload["executed"]), "errors": payload["errors"],
                           "equity": payload["equity"], "at": stamp})
        except Exception:
            log.exception("could not persist core rebalance")


service_core: CoreService | None = None


def get_core_service(engine_service) -> CoreService:
    global service_core
    if service_core is None or service_core.svc is not engine_service:
        service_core = CoreService(engine_service)
    return service_core
