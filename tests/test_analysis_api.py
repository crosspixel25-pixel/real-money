"""The analysis and MT5-terminal endpoints, and the venue data they depend on.

The point of these tests is honesty: when the venue refuses, the response says so.
"""
from __future__ import annotations

import pytest

from trading_engine.analysis import venue_data


# ───────────────────────── venue data (no network) ─────────────────────────
def fake_fetcher(mark, history):
    def _f(base, path, params=None, timeout=8.0):
        if path.endswith("premiumIndex"):
            return mark
        if path.endswith("fundingRate"):
            return history
        raise AssertionError(f"unexpected path {path}")
    return _f


def test_funding_snapshot_uses_the_venue_interval_and_reports_context():
    mark = {"symbol": "BTCUSDT", "markPrice": "101000", "indexPrice": "100800",
            "lastFundingRate": "0.0001", "nextFundingTime": 1767225600000}
    history = [{"fundingRate": str(r)} for r in (0.0001, 0.0002, -0.0001, 0.0, 0.00015, 0.0001, 0.0, 0.00012)]
    out = venue_data.funding_snapshot("BTCUSDT", fetcher=fake_fetcher(mark, history))
    assert out["available"] is True
    assert out["pct_per_interval"] == pytest.approx(0.01)
    assert out["interval_source"].startswith("assumed 8h")      # premiumIndex does not carry the interval
    assert out["next_funding_at"].startswith("2026-01-01")
    assert out["basis"]["bps"] == pytest.approx(19.84, abs=0.05)  # 200 above 100800
    assert out["history_points"] == 8
    assert out["zscore"]["available"] is True


def test_funding_snapshot_returns_the_real_failure_not_a_zero():
    def boom(base, path, params=None, timeout=8.0):
        raise OSError("HTTP Error 451: Unavailable For Legal Reasons")
    out = venue_data.funding_snapshot("BTCUSDT", fetcher=boom)
    assert out["available"] is False
    assert "451" in out["reason"]
    assert "perpetual" in out["note"]


def test_order_book_reading():
    book = {"bids": [["100.0", "2"], ["99.5", "3"]], "asks": [["100.5", "1"], ["101.0", "1"]]}
    out = venue_data.order_book("BTCUSDT", fetcher=lambda *a, **k: book)
    assert out["available"] is True
    assert out["spread"] == pytest.approx(0.5)
    assert out["imbalance_pct"] > 0        # more resting bids than asks


# ───────────────────────── endpoints ─────────────────────────
@pytest.fixture(scope="module")
def client():
    import os, tempfile
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/analysis_api.db")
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


def test_analysis_returns_indicators_structure_and_volume(client):
    r = client.get("/api/analysis/EURUSD", params={"timeframe": "1h", "funding": "false"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["available"] is True
    assert d["timeframe"] == "H1"                       # "1h" is accepted and normalised
    assert 0 <= d["indicators"]["rsi14"] <= 100
    assert d["structure"]["structure"]["bias"] in ("up", "down", "range", "unknown")
    assert "poc" in d["structure"]["volume_profile"] or d["structure"]["volume_profile"]["available"] is False
    assert d["funding"]["available"] is False            # not requested, and says so


def test_analysis_rejects_an_unknown_timeframe_with_advice(client):
    r = client.get("/api/analysis/EURUSD", params={"timeframe": "3w"})
    assert r.status_code == 422
    assert "H1" in r.json()["detail"]


def test_analysis_404s_for_an_unknown_symbol(client):
    r = client.get("/api/analysis/NOSUCHPAIR", params={"timeframe": "H1"})
    assert r.status_code in (404, 502)


def test_mt5_terminal_states_the_truth_about_this_host(client):
    r = client.get("/api/mt5/terminal")
    assert r.status_code == 200
    d = r.json()
    assert d["windows_only"] is True
    assert isinstance(d["usable"], bool)
    assert "platform" in d and d["platform"]
    # on a Linux test host there is no terminal, and it must say why rather than pretend
    if not d["usable"]:
        assert d["probe"]["package_installed"] is False or "reason" in d["probe"]
        assert "Windows" in d["next_step"]
    assert d["note"].startswith("nothing here places an order")
