"""Strategy API: core allocation, order preview, evidence and the rebalance gate.

Real router, real database, real allocator over the bundled daily archive. The only thing stubbed
is the broker (by running with the default paper account), so the numbers returned here are the
same numbers the dashboard shows.
"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/strategy_test.db"
    os.environ["SECRET_KEY"] = "unit-test-secret-key-not-for-production"
    os.environ["ENV"] = "test"
    from backend.app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def headers(client):
    r = client.post("/api/auth/login", json={"email": "demo@bomeki.ai", "password": "demo-password-123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_endpoints_require_auth(client):
    assert client.get("/api/strategy/core").status_code in (401, 403)
    assert client.get("/api/strategy/evidence").status_code in (401, 403)


def test_core_allocation_shape(client, headers):
    r = client.get("/api/strategy/core", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    for key in ("as_of", "positions", "invested_pct", "cash_pct", "vol_scale", "data_note",
                "config", "data_source"):
        assert key in body
    assert body["positions"], "the allocator must report on every asset in the universe"
    assert abs(body["invested_pct"] + body["cash_pct"] - 100.0) < 0.01
    assert 0.0 <= body["vol_scale"] <= 1.0
    assert "not a live quote" in body["data_note"]


def test_allocation_declares_its_data_date(client, headers):
    body = client.get("/api/strategy/core", headers=headers).json()
    assert len(body["as_of"]) == 10, "date of the data used must always be visible"


def test_every_asset_explains_itself(client, headers):
    body = client.get("/api/strategy/core", headers=headers).json()
    for p in body["positions"]:
        assert p["reason"].startswith(p["symbol"])
        assert "%" in p["reason"]


def test_order_preview_is_priced_and_costed(client, headers):
    r = client.get("/api/strategy/core/orders", params={"equity": 1000}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["equity_usd"] == 1000.0
    assert "orders" in body and "skipped" in body
    assert body["est_cost_pct_equity"] < 1.0


def test_order_preview_never_inflates_a_small_account(client, headers):
    """A $10 account cannot fund every leg at the $5 venue minimum.

    The invariant holds regardless of what the allocator currently wants to hold (as of the last
    bar in the archive it correctly wants 100% cash): no order is ever placed below the minimum,
    and any leg it cannot fund is reported as skipped rather than made bigger.
    """
    body = client.get("/api/strategy/core/orders", params={"equity": 10}, headers=headers).json()
    for o in body["orders"]:
        assert o["notional_usd"] >= 5.0, "an order was inflated to clear the venue minimum"
    if body["target_weights"]:
        assert body["skipped"], "a $10 account must report skips instead of scaling orders up"
    for s in body["skipped"]:
        assert s["reason"]


def test_equity_curve_is_monotonic_in_time(client, headers):
    r = client.get("/api/strategy/core/equity-curve", params={"start": "2021-01-01"}, headers=headers)
    assert r.status_code == 200, r.text
    curve = r.json()["curve"]
    assert len(curve) > 50
    dates = [p["date"] for p in curve]
    assert dates == sorted(dates)
    assert all(p["equity"] > 0 for p in curve)


def test_registry_reports_the_failed_strategies_honestly(client, headers):
    reg = client.get("/api/strategy/registry", headers=headers).json()
    assert reg["core"]["status"] == "active"
    for name in ("trend_pullback", "breakout", "range_fade"):
        assert reg[name]["status"] == "research-only"
        assert reg[name]["enabled_by_default"] is False
        assert reg[name]["note"]


def test_evidence_includes_negative_results(client, headers):
    ev = client.get("/api/strategy/evidence", headers=headers).json()
    assert ev["intraday"]["verdict"] == "rejected"
    assert ev["intraday"]["train_2021_2023"]["expectancy_r"] < 0
    assert ev["core"]["walk_forward"]["efficiency"] < 0.3
    assert any("not a guarantee" in s.lower() for s in ev["what_this_is_not"])
    assert len(ev["core"]["honest_summary"]) >= 4


def test_rebalance_defaults_to_dry_run(client, headers):
    r = client.post("/api/strategy/core/rebalance", json={}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["dry_run"] is True
    assert body["executed"] == [], "a dry run must never place an order"


def test_rebalance_reports_where_its_data_came_from(client, headers):
    body = client.post("/api/strategy/core/rebalance", json={"dry_run": True}, headers=headers).json()
    assert body["data_source"]
    assert body["as_of"]
    assert isinstance(body["summary"], str) and body["summary"]


# ---------------------------------------------------------------- served standalone dashboard
def test_preview_page_is_served_by_the_api(client):
    """The same standalone page is served same-origin so its buttons can act without configuration."""
    r = client.get("/preview")
    assert r.status_code == 200, r.text
    body = r.text
    assert "BOMEKI" in body
    assert "openConnect" in body, "the page must ship its real connection layer"
    assert "Static snapshot" not in body, "the dead-button message must be gone"
    assert "api/engine/start" in body and "api/engine/cycle" in body, "actions must call the real API"


def test_preview_page_has_no_baked_snapshot(client):
    """Served live: data comes from the API after login, not from a frozen export."""
    body = client.get("/preview").text
    assert "const SNAPSHOT = null;" in body
