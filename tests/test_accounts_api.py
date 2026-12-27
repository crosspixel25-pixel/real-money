"""Account onboarding API: link, list, patch, select, delete.

Uses a temporary SQLite file and FastAPI's TestClient so the real router, encryption and
audit trail are exercised. No exchange call is made (the probe is stubbed for the network-free
paths and left real only where it cannot reach the internet).
"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/accounts_test.db"
    os.environ["SECRET_KEY"] = "unit-test-secret-key-not-for-production"
    os.environ["ENV"] = "test"
    from backend.app.main import app  # imported after env is set
    with TestClient(app) as c:
        yield c


def _token(client) -> str:
    r = client.post("/api/auth/login", json={"email": "demo@bomeki.ai", "password": "demo-password-123"})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def _headers(client):
    return {"Authorization": f"Bearer {_token(client)}"}


def test_venues_are_published(client):
    r = client.get("/api/accounts/venues", headers=_headers(client))
    assert r.status_code == 200
    venues = r.json()
    assert set(venues) >= {"paper", "mt5", "binance_spot", "binance_futures"}
    assert venues["binance_spot"]["short"] is False          # spot cannot short
    assert venues["binance_futures"]["live_capable"] is True


def test_link_list_patch_and_remove(client):
    h = _headers(client)

    created = client.post("/api/accounts", headers=h, json={
        "venue": "binance_spot", "label": "Unit testnet", "testnet": True,
        "api_key": "k" * 32, "api_secret": "s" * 32,
    })
    assert created.status_code == 200, created.text
    acct = created.json()
    assert acct["venue"] == "binance_spot"
    assert acct["account_type"] == "demo"          # testnet -> demo
    assert "secret" not in acct and "api_secret" not in acct   # never echoed back
    assert acct["credential_hint"] == "api key stored"

    listed = client.get("/api/accounts", headers=h).json()
    assert any(a["id"] == acct["id"] for a in listed)

    patched = client.patch(f"/api/accounts/{acct['id']}", headers=h,
                           json={"label": "Renamed", "testnet": False})
    assert patched.status_code == 200
    assert patched.json()["label"] == "Renamed"
    assert patched.json()["account_type"] == "real"            # live keys now

    assert client.delete(f"/api/accounts/{acct['id']}", headers=h).status_code == 200
    assert all(a["id"] != acct["id"] for a in client.get("/api/accounts", headers=h).json())


def test_data_only_account_needs_no_credentials(client):
    h = _headers(client)
    r = client.post("/api/accounts", headers=h, json={"venue": "binance_spot", "label": "prices only"})
    assert r.status_code == 200
    body = r.json()
    assert body["account_type"] == "data_only"
    assert body["credential_hint"] == "public data only (paper)"
    client.delete(f"/api/accounts/{body['id']}", headers=h)


def test_half_a_key_is_rejected(client):
    r = client.post("/api/accounts", headers=_headers(client),
                    json={"venue": "binance_spot", "api_key": "only-a-key"})
    assert r.status_code == 400
    assert "BOTH" in r.json()["detail"] or "both" in r.json()["detail"].lower()


def test_mt5_requires_login_and_server(client):
    r = client.post("/api/accounts", headers=_headers(client), json={"venue": "mt5", "password": "x"})
    assert r.status_code == 400
