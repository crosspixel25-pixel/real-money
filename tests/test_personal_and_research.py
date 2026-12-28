"""Personal (single-password) mode and the pre-trade research brief."""
from __future__ import annotations

import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/personal_test.db")
    os.environ.setdefault("SECRET_KEY", "unit-test-secret-key-not-for-production")
    os.environ.setdefault("ENV", "test")
    from backend.app.main import app

    with TestClient(app) as c:
        yield c


def test_auth_mode_reports_a_personal_installation(client):
    r = client.get("/api/auth/mode")
    assert r.status_code == 200
    body = r.json()
    assert body["personal"] is True
    assert body["requires"] == "password"
    assert body["registration"] is False
    assert "password" in body["note"].lower()


def test_the_right_password_signs_in_and_returns_the_same_account(client):
    from backend.app.config import settings
    r = client.post("/api/auth/passcode", json={"password": settings.app_passcode})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200
    assert me.json()["role"] == "admin"


def test_a_wrong_password_is_refused_and_nothing_is_issued(client):
    r = client.post("/api/auth/passcode", json={"password": "definitely-not-it"})
    assert r.status_code == 401
    assert "password" in r.json()["detail"].lower()
    assert "access_token" not in r.json()


def test_passcode_login_is_case_sensitive(client):
    from backend.app.config import settings
    if settings.app_passcode.lower() == settings.app_passcode:
        pytest.skip("passcode has no upper-case characters to flip")
    r = client.post("/api/auth/passcode", json={"password": settings.app_passcode.upper()})
    assert r.status_code == 401


def test_blank_password_is_a_validation_error_not_a_crash(client):
    assert client.post("/api/auth/passcode", json={"password": ""}).status_code == 422


def test_research_brief_grades_a_clean_setup():
    from types import SimpleNamespace as NS

    from trading_engine.research_brief import build_brief

    sig = NS(side=NS(value="SELL"), entry=1.0850, stop_loss=1.0870, take_profit=1.0800, symbol="EURUSD")
    snap = {"close": 1.0850, "atr": 0.0012, "atr_avg20": 0.0010, "ema50": 1.09, "ema200": 1.10,
            "macd_hist": -0.0002, "rsi": 41, "prev_low": 1.0805, "prev_high": 1.0920,
            "session": "London", "htf": {"ema50": 1.11, "ema200": 1.09}}
    info = NS(spread_points=12, point=0.00001, asset_class="forex")
    brief = build_brief(sig, snap, info, [])
    assert brief["score"] == 71
    assert brief["against"] == 0
    assert brief["unknown"] == 2
    names = [c["name"] for c in brief["checks"]]
    assert "Scheduled news / central-bank events" in names
    # the two blind spots must be reported as unchecked, never silently passed
    assert [c["verdict"] for c in brief["checks"] if c["name"].startswith("Headlines")] == ["not checked"]


def test_research_brief_never_invents_data_when_the_snapshot_is_empty():
    from types import SimpleNamespace as NS

    from trading_engine.research_brief import build_brief

    sig = NS(side=NS(value="BUY"), entry=100.0, stop_loss=99.0, take_profit=102.0, symbol="XAUUSD")
    brief = build_brief(sig, {}, NS(spread_points=0, point=0.0, asset_class="metal"), [])
    # with an empty snapshot the only support it can honestly give is "nothing else is open"
    assert brief["supports"] <= 1
    assert brief["unknown"] >= 6
    data_checks = {"Cost of the round trip", "Volatility now vs its own normal",
                   "Trend on two timeframes", "Momentum agrees", "Room to run"}
    for c in brief["checks"]:
        if c["name"] in data_checks:
            assert c["verdict"] == "not checked", f"{c['name']} claimed something without data"
    assert "does not predict" in " ".join(brief["limitations"])
