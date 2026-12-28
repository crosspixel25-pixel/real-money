"""Broker symbol resolution: match what the account offers, never guess, never invent."""
from __future__ import annotations

import pytest

from trading_engine.instruments.mapping import map_instruments, resolve_symbol

BROKER = ["EURUSD.a", "GBPUSD.a", "USDJPY.a", "GOLD.a", "SILVER", "USTEC.a", "US500", "WS30",
          "BTCUSD", "EURJPY.m"]


def test_exact_match_wins():
    r = resolve_symbol("BTCUSD", BROKER)
    assert r.resolved == "BTCUSD" and r.confidence == "exact"


def test_suffix_is_resolved():
    r = resolve_symbol("EURUSD", BROKER)
    assert r.resolved == "EURUSD.a" and r.confidence == "suffix"


def test_alias_maps_gold_and_indices():
    assert resolve_symbol("XAUUSD", BROKER).resolved == "GOLD.a"
    assert resolve_symbol("XAGUSD", BROKER).resolved == "SILVER"
    assert resolve_symbol("US30", BROKER).resolved == "WS30"
    assert resolve_symbol("SPX500", BROKER).resolved == "US500"
    assert resolve_symbol("NAS100", BROKER).resolved == "USTEC.a"


def test_unknown_instrument_is_reported_not_invented():
    r = resolve_symbol("AUDNZD", BROKER)
    assert r.resolved is None
    assert "no symbol on this account" in r.note


def test_two_equally_good_candidates_are_ambiguous_not_guessed():
    r = resolve_symbol("EURUSD", ["EURUSD.a", "EURUSD.m"])
    assert r.resolved is None and r.confidence == "ambiguous"
    assert sorted(r.candidates) == ["EURUSD.a", "EURUSD.m"]
    assert "wrong instrument" in r.note


def test_a_long_suffix_is_not_treated_as_a_variant():
    # 'EURUSDfuture2027' is a different instrument, not a naming variant
    r = resolve_symbol("EURUSD", ["EURUSDfuture2027"])
    assert r.resolved is None


def test_whole_watchlist_report_shape():
    report = map_instruments(["EURUSD", "XAUUSD", "AUDNZD"], BROKER)
    assert report["mapped"] == {"EURUSD": "EURUSD.a", "XAUUSD": "GOLD.a"}
    assert report["unmapped"] == ["AUDNZD"]
    assert report["all_resolved"] is False
    assert report["available_count"] == len(BROKER)
    assert {d["expected"] for d in report["details"]} == {"EURUSD", "XAUUSD", "AUDNZD"}


def test_case_and_separators_are_ignored():
    assert resolve_symbol("eurusd", ["EUR/USD"]).resolved == "EUR/USD"
    assert resolve_symbol("XAUUSD", ["xau-usd"]).resolved == "xau-usd"


# --------------------------------------------------------------------------- API honesty
@pytest.fixture(scope="module")
def client():
    import os, tempfile
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/map_test.db")
    os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-not-for-production")
    os.environ.setdefault("ENV", "test")
    from fastapi.testclient import TestClient
    from backend.app.main import app

    with TestClient(app) as c:
        from backend.app.config import settings
        r = c.post("/api/auth/passcode", json={"password": settings.app_passcode})
        token = r.json()["access_token"] if r.status_code == 200 else c.post(
            "/api/auth/login", json={"email": "demo@bomeki.ai", "password": "demo-password-123"}).json()["access_token"]
        c.headers.update({"Authorization": f"Bearer {token}"})
        yield c


def test_symbol_map_refuses_a_non_mt5_account_with_a_reason(client):
    acct = client.post("/api/accounts", json={"venue": "binance_spot", "label": "spot", "testnet": True,
                                              "api_key": "", "api_secret": ""}).json()
    r = client.post(f"/api/accounts/{acct['id']}/symbol-map", json={"symbols": ["EURUSD"]})
    assert r.status_code == 409
    assert "MetaTrader 5" in r.json()["detail"]
    client.delete(f"/api/accounts/{acct['id']}")


def test_symbol_map_is_honest_when_mt5_is_unavailable(client):
    acct = client.post("/api/accounts", json={"venue": "mt5", "label": "mt5", "login": 12345678,
                                              "password": "x", "server": "Broker-Demo"}).json()
    r = client.post(f"/api/accounts/{acct['id']}/symbol-map", json={})
    assert r.status_code in (409, 200)
    if r.status_code == 409:
        detail = r.json()["detail"].lower()
        assert "windows" in detail or "refused" in detail
    else:
        assert "mapped" in r.json()
    client.delete(f"/api/accounts/{acct['id']}")
