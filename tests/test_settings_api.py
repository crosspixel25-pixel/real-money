"""Settings: one registry, validated writes, honest read-backs.

These tests use the real router and a real (temporary) database. They check the three promises the
screen makes: every field is described and has a value; a rejected value is never stored; and the
value you read afterwards is the value the server has.
"""
import os
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/settings_test.db"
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


EXPECTED_KEYS = {
    "risk_per_trade_pct", "max_daily_loss_pct", "max_drawdown_pct", "max_open_positions",
    "max_trades_per_day", "min_risk_reward",
    "scan_interval_sec", "ai_filter_enabled", "min_signal_quality", "session_filter_enabled",
    "news_before_min", "news_after_min", "news_medium_too",
    "enabled_strategies", "enabled_instruments",
}


def test_settings_require_auth(client):
    assert client.get("/api/settings").status_code in (401, 403)
    assert client.put("/api/settings", json={"values": {}}).status_code in (401, 403)


def test_every_major_setting_is_described(client, headers):
    body = client.get("/api/settings", headers=headers).json()
    keys = {f["key"] for f in body["fields"]}
    assert keys == EXPECTED_KEYS, f"registry drifted: {keys ^ EXPECTED_KEYS}"
    assert len(body["groups"]) == 4
    for f in body["fields"]:
        # a control cannot exist without a label, a default and help text behind it
        assert f["label"] and f["help"], f
        assert f["default"] is not None, f
        assert f["source"] in ("saved", "default", "database", "engine")
        if f["kind"] == "number":
            assert f["min"] is not None and f["max"] is not None and f["min"] < f["max"], f
        if f["kind"] in ("multi",):
            assert f["options"], f


def test_nothing_places_an_order(client, headers):
    body = client.get("/api/settings", headers=headers).json()
    assert "nothing here places an order" in body["note"]


def test_saved_value_is_read_back(client, headers):
    r = client.put("/api/settings", headers=headers,
                   json={"values": {"risk_per_trade_pct": 0.5, "news_before_min": 45}})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["values"]["risk_per_trade_pct"] == 0.5
    assert body["values"]["news_before_min"] == 45
    assert body["sources"]["risk_per_trade_pct"] == "saved"     # just written by this call

    again = client.get("/api/settings", headers=headers).json()
    assert again["values"]["risk_per_trade_pct"] == 0.5
    assert again["values"]["news_before_min"] == 45
    assert again["sources"]["risk_per_trade_pct"] in ("saved", "engine", "database")


def test_out_of_range_is_rejected_and_not_stored(client, headers):
    before = client.get("/api/settings", headers=headers).json()["values"]["risk_per_trade_pct"]
    r = client.put("/api/settings", headers=headers, json={"values": {"risk_per_trade_pct": 99}})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert detail["fields"]["risk_per_trade_pct"].startswith("must be between")
    after = client.get("/api/settings", headers=headers).json()["values"]["risk_per_trade_pct"]
    assert after == before, "a rejected value must never be stored"


def test_unknown_key_is_rejected(client, headers):
    r = client.put("/api/settings", headers=headers, json={"values": {"make_me_a_millionaire": True}})
    assert r.status_code == 422
    assert r.json()["detail"]["fields"]["make_me_a_millionaire"] == "unknown setting"


def test_apply_reports_a_job_rather_than_pretending(client, headers):
    """`apply` returns immediately and says a restart is running (or that it is not), never "done"
    before the engine is actually back."""
    r = client.put("/api/settings", headers=headers,
                   json={"values": {"scan_interval_sec": 30}, "apply": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert isinstance(body["applying"], bool)
    assert "job" in body and body["job"]["state"] in ("idle", "running", "done", "failed")
    if body["applying"]:
        assert body["note"].startswith("saved and the engine is restarting")
        assert body["job"]["state"] == "running"
    else:
        assert body["note"].startswith("saved"), body["note"]


def test_reset_restores_defaults(client, headers):
    client.put("/api/settings", headers=headers,
               json={"values": {"risk_per_trade_pct": 0.5, "min_signal_quality": 75}})
    r = client.post("/api/settings/reset", headers=headers)
    assert r.status_code == 200, r.text
    assert "defaults restored" in r.json()["note"]
    body = client.get("/api/settings", headers=headers).json()
    defaults = {f["key"]: f["default"] for f in body["fields"]}
    for key in ("risk_per_trade_pct", "min_signal_quality", "news_before_min", "scan_interval_sec"):
        assert body["values"][key] == defaults[key], key
        # `default`, or `engine` once the restart has landed with those defaults — never "saved"
        assert body["sources"][key] in ("default", "engine"), key
