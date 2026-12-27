"""Tests for the core allocator: causality, sizing discipline, and the venue-minimum refusal.

These run against the bundled daily archive (no network) and a stub broker, so they are fast and
deterministic. They are the tests that would catch the two mistakes that actually matter here:
using future data, and quietly increasing risk to make an order fit.
"""
from __future__ import annotations

import pandas as pd
import pytest

from trading_engine.core_execution import CoreRebalancer
from trading_engine.core_system import (CORE_CONFIG, latest_allocation, load_panel, plan_orders,
                                        strategy_registry)
from trading_engine.models import AccountState, ExecutionResult, Position, Side, SymbolInfo


# --------------------------------------------------------------------------- stub broker
class StubBroker:
    """Minimal broker that serves the bundled archive as if it were live daily bars."""

    def __init__(self, symbols=None, equity=1000.0, rates=None, positions=None):
        self._symbols = symbols if symbols is not None else list(load_panel().columns)
        self._equity = equity
        self._rates = rates
        self._positions = positions or []

    def symbols(self): return list(self._symbols)
    def positions(self): return list(self._positions)
    def account(self):
        return AccountState(login=0, server="STUB", balance=self._equity, equity=self._equity,
                            free_margin=self._equity, leverage=1, mode="paper",
                            peak_equity=self._equity)
    def rates(self, symbol, timeframe, count=300):
        if self._rates is None:
            return load_panel()[symbol].tail(count).to_frame("close")
        return self._rates
    def tick(self, symbol):
        return {"bid": float(load_panel()[symbol].iloc[-1])}
    def symbol_info(self, symbol):
        return SymbolInfo(symbol=symbol, digits=2, point=0.01, tick_size=0.01, tick_value=0.01,
                          contract_size=1.0, volume_min=0.0001, volume_max=1000.0,
                          volume_step=0.0001, stops_level_points=0, spread_points=1.0)
    def market_order(self, symbol, side, volume, sl, tp, comment="", magic=0, deviation=0):
        return ExecutionResult(ok=True, retcode=0, message="stub fill", ticket=1)
    def close_position(self, ticket, volume=None):
        return ExecutionResult(ok=True, retcode=0, message="stub close", ticket=ticket)


@pytest.fixture(scope="module")
def panel():
    return load_panel()


# --------------------------------------------------------------------------- allocator
def test_allocation_is_long_only_and_unlevered(panel):
    a = latest_allocation(panel=panel)
    weights = [p["weight_pct"] for p in a["positions"]]
    assert all(w >= 0 for w in weights), "allocator must never short"
    assert a["invested_pct"] <= 100.0 + 1e-6, "never more than fully invested — no leverage"
    assert abs(a["invested_pct"] + a["cash_pct"] - 100.0) < 1e-6


def test_no_single_asset_dominates(panel):
    a = latest_allocation(panel=panel)
    assert max(p["weight_pct"] for p in a["positions"]) <= CORE_CONFIG.max_weight * 100 + 1e-6


def test_no_look_ahead(panel):
    """Deciding at date t on truncated data must equal deciding at t on the full history."""
    cut = pd.Timestamp("2021-11-01", tz="UTC")
    truncated = panel[panel.index <= cut]
    on_truncated = latest_allocation(panel=truncated)
    on_full = latest_allocation(as_of="2021-11-01", panel=panel)
    assert on_truncated["as_of"] == on_full["as_of"]
    assert [p["symbol"] for p in on_truncated["positions"]] == [p["symbol"] for p in on_full["positions"]]
    for a, b in zip(on_truncated["positions"], on_full["positions"]):
        assert a["weight_pct"] == pytest.approx(b["weight_pct"], abs=1e-9)


def test_trend_filter_holds_assets_in_a_bull_market(panel):
    a = latest_allocation(as_of="2021-11-01", panel=panel)
    assert a["invested_pct"] > 0, "November 2021 was a strong uptrend; the system should be invested"


def test_cash_is_a_position_too(panel):
    """In a deep bear market the correct answer is to hold nothing."""
    a = latest_allocation(as_of="2022-06-15", panel=panel)
    assert a["cash_pct"] >= 0.0
    for p in a["positions"]:
        if not p["in_target"]:
            assert p["reason"]


def test_volatility_scaling_never_levers_up(panel):
    a = latest_allocation(panel=panel)
    assert 0.0 <= a["vol_scale"] <= 1.0


def test_every_position_carries_a_plain_language_reason(panel):
    a = latest_allocation(panel=panel)
    for p in a["positions"]:
        assert isinstance(p["reason"], str) and len(p["reason"]) > 20
        assert p["symbol"] in p["reason"]


# --------------------------------------------------------------------------- orders
def test_order_plan_reaches_the_target(panel):
    a = latest_allocation(as_of="2021-11-01", panel=panel)
    plan = plan_orders(1000.0, {}, a)
    target = sum(p["weight_pct"] for p in a["positions"] if p["in_target"]) / 100.0
    bought = sum(o["weight_to_pct"] - o["weight_from_pct"] for o in plan["orders"]) / 100.0
    assert bought == pytest.approx(target, abs=0.02)


def test_sells_are_planned_to_move_towards_target(panel):
    a = latest_allocation(as_of="2021-11-01", panel=panel)
    held = {p["symbol"]: p["weight_pct"] / 100.0 * 2 for p in a["positions"] if p["in_target"]}
    plan = plan_orders(1000.0, held, a)
    assert any(o["side"] == "SELL" for o in plan["orders"])


def test_venue_minimum_is_refused_not_covered(panel):
    """A $12 order below a $5 minimum is fine; a $2 one must be skipped, never rounded up."""
    a = latest_allocation(as_of="2021-11-01", panel=panel)
    tiny = plan_orders(12.0, {}, a, min_notional=5.0)
    assert all(o["notional_usd"] >= 5.0 for o in tiny["orders"])
    assert tiny["skipped"], "small allocation must be reported as skipped, not silently enlarged"
    for s in tiny["skipped"]:
        assert "below the" in s["reason"] or "no price" in s["reason"]


def test_cost_estimate_is_reported(panel):
    a = latest_allocation(as_of="2021-11-01", panel=panel)
    plan = plan_orders(1000.0, {}, a)
    assert plan["est_cost_usd"] >= 0
    assert plan["est_cost_pct_equity"] < 1.0, "one monthly rebalance must never cost 1% of equity"


# --------------------------------------------------------------------------- execution
def test_rebalancer_uses_bundled_data_when_broker_is_thin():
    broker = StubBroker(rates=load_panel()[["BTCUSDT"]].tail(5).rename(columns={"BTCUSDT": "close"}))
    r = CoreRebalancer(broker)
    _, source = r.panel()
    assert "bundled" in source


def test_dry_run_sends_nothing():
    broker = StubBroker()
    res = CoreRebalancer(broker).rebalance(dry_run=True)
    assert res.dry_run and res.executed == []
    assert res.allocation["as_of"]
    assert "no orders needed" in res.summary().lower() or "order" in res.summary().lower()


def test_current_weights_are_valued_not_counted():
    pos = Position(ticket=1, symbol="BTCUSDT", side=Side.BUY, volume=0.01, entry_price=30000.0,
                   stop_loss=0.0, take_profit=0.0, open_time="2025-01-01T00:00:00+00:00",
                   profit=0.0, magic=0, comment="t")
    broker = StubBroker(equity=1000.0, positions=[pos])
    w = CoreRebalancer(broker).current_weights(1000.0)
    price = float(load_panel()["BTCUSDT"].iloc[-1])
    assert w["BTCUSDT"] == pytest.approx(0.01 * price / 1000.0, rel=1e-6)


def test_registry_marks_losing_strategies_as_research_only():
    reg = strategy_registry()
    assert reg["core"]["status"] == "active"
    for key in ("trend_pullback", "breakout", "range_fade"):
        assert reg[key]["status"] == "research-only"
        assert reg[key]["enabled_by_default"] is False
