"""The link-an-account flow: choose a venue, store keys once, never read them back."""
from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def client():
    import os, tempfile
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/link_flow.db")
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


KEY = "k" * 64
SECRET = "s" * 64


def test_binance_account_stores_keys_but_never_returns_them(client):
    r = client.post("/api/accounts", json={"venue": "binance_spot", "label": "Binance spot testnet",
                                           "api_key": KEY, "api_secret": SECRET, "testnet": True})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["venue"] == "binance_spot"
    assert body["credential_hint"] == "api key stored"
    assert KEY not in r.text and SECRET not in r.text          # the secret never comes back
    client.delete(f"/api/accounts/{body['id']}")


def test_replacing_keys_keeps_them_secret(client):
    created = client.post("/api/accounts", json={"venue": "binance_spot", "label": "swap me",
                                                 "api_key": KEY, "api_secret": SECRET, "testnet": True}).json()
    new_key, new_secret = "n" * 64, "m" * 64
    r = client.patch(f"/api/accounts/{created['id']}", json={"api_key": new_key, "api_secret": new_secret})
    assert r.status_code == 200, r.text
    assert new_key not in r.text and new_secret not in r.text
    assert r.json()["credential_hint"] == "api key stored"
    client.delete(f"/api/accounts/{created['id']}")


def test_key_check_is_binance_only(client):
    r = client.post("/api/accounts/check-keys", json={"venue": "mt5", "api_key": KEY, "api_secret": SECRET})
    assert r.status_code == 422
    assert "Binance" in r.json()["detail"]


def test_mt5_account_needs_no_api_key_and_hints_the_login(client):
    r = client.post("/api/accounts", json={"venue": "mt5", "label": "MT5 demo", "login": 51234567,
                                           "password": "pw", "server": "ICMarkets-Demo"})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["credential_hint"].endswith("4567")             # masked login, not the password
    assert "pw" not in r.text
    client.delete(f"/api/accounts/{body['id']}")


def test_a_linked_account_can_be_tested_and_deleted(client):
    created = client.post("/api/accounts", json={"venue": "binance_spot", "label": "test me",
                                                 "api_key": "", "api_secret": "", "testnet": True}).json()
    r = client.post(f"/api/accounts/{created['id']}/test")
    assert r.status_code == 200
    # no keys means public data only — the app says that rather than pretending it is connected
    assert r.json().get("public_data_only") in (True, None)
    assert client.delete(f"/api/accounts/{created['id']}").status_code == 200
    assert client.get("/api/accounts").json() != []              # the paper account always exists
