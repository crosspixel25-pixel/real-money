"""Linking Binance: honest error mapping and a test-before-save flow.

The sandbox this repo is developed in cannot reach Binance (HTTP 451 from every Binance host), so the
invariants below are written to hold in both worlds: they never assert "the network works", only that
the app tells the truth about what happened.
"""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

from trading_engine.execution.binance_broker import BinanceError, _diagnose_hint


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/binance_test.db")
    os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-not-for-production")
    os.environ.setdefault("ENV", "test")
    from backend.app.main import app

    with TestClient(app) as c:
        r = c.post("/api/auth/passcode", json={"password": __import__("backend.app.config",
                                                                     fromlist=["settings"]).settings.app_passcode})
        token = r.json().get("access_token") if r.status_code == 200 else None
        if not token:
            r = c.post("/api/auth/login", json={"email": "demo@bomeki.ai", "password": "demo-password-123"})
            token = r.json()["access_token"]
        c.headers.update({"Authorization": f"Bearer {token}"})
        yield c


def test_geo_block_explains_it_is_not_a_key_problem():
    hint = _diagnose_hint(BinanceError(451, 0, "restricted location"))
    assert "region" in hint.lower() or "restricted" in hint.lower()
    assert "vps" in hint.lower() or "own computer" in hint.lower()


def test_bad_key_hint_names_permissions_and_withdrawals():
    hint = _diagnose_hint(BinanceError(401, -2015, "Invalid API-key, IP, or permissions for action"))
    low = hint.lower()
    assert "permission" in low and "ip" in low
    assert "withdraw" in low


def test_signature_and_clock_hints_are_distinct():
    assert "secret" in _diagnose_hint(BinanceError(400, -1022, "Signature for this request is not valid")).lower()
    assert "clock" in _diagnose_hint(BinanceError(400, -1021, "Timestamp outside of recvWindow")).lower()


def test_check_keys_refuses_obviously_truncated_credentials(client):
    r = client.post("/api/accounts/check-keys", json={"venue": "binance_spot", "api_key": "abc",
                                                     "api_secret": "def"})
    assert r.status_code == 422


def test_check_keys_is_binance_only(client):
    r = client.post("/api/accounts/check-keys", json={"venue": "mt5", "api_key": "abcdefghijkl",
                                                     "api_secret": "mnopqrstuvwx"})
    assert r.status_code == 422
    assert "binance" in r.json()["detail"].lower()


def test_check_keys_never_invents_success(client):
    r = client.post("/api/accounts/check-keys", json={"venue": "binance_spot",
                                                     "api_key": "A" * 64, "api_secret": "B" * 64,
                                                     "testnet": True})
    assert r.status_code == 200, r.text
    body = r.json()
    if body.get("ok"):
        # a success must be backed by real checks that all passed
        assert body["checks"], "claimed success without performing any check"
        assert all(c["ok"] for c in body["checks"])
    else:
        assert body.get("error"), "a failure must carry the exchange's own error text"
        assert body.get("hint"), "a failure must tell the user what to fix"
        assert body.get("next_step")


def test_saving_with_no_keys_is_allowed_but_labelled_public_data_only(client):
    r = client.post("/api/accounts", json={"venue": "binance_spot", "label": "watch only", "testnet": True,
                                           "api_key": "", "api_secret": ""})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["credential_hint"] in ("public data only (paper)", "no credentials", "api key stored")
    acct_id = body["id"]
    report = client.post(f"/api/accounts/{acct_id}/test")
    assert report.status_code == 200
    rep = report.json()
    # whatever the network says, the app must not claim it can place real orders without keys
    if rep.get("ok"):
        assert rep.get("public_data_only") is True
    client.delete(f"/api/accounts/{acct_id}")
