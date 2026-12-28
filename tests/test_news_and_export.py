"""Scheduled-event blackout, its honesty rules, and the CSV export of trades."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from trading_engine.news_guard import NewsGuard, symbol_currencies


def _write(events: list[dict]) -> str:
    path = os.path.join(tempfile.mkdtemp(), "events.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"events": events}, fh)
    return path


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def test_symbol_currency_split():
    assert symbol_currencies("EURUSD") == ["EUR", "USD"]
    assert symbol_currencies("BTCUSDT") == ["BTC", "USDT"]
    assert symbol_currencies("XAUUSD") == ["XAU", "USD"]
    assert symbol_currencies("") == []


def test_a_row_without_a_timezone_is_reported_not_guessed():
    path = _write([{"at": "2027-01-08T13:30:00", "name": "No timezone", "impact": "high"}])
    guard = NewsGuard(path)
    st = guard.status()
    assert st["events_loaded"] == 0
    assert st["bad_rows"] and "timezone" in st["bad_rows"][0]


def test_missing_file_means_not_configured_and_says_so(tmp_path):
    guard = NewsGuard(str(tmp_path / "nothing-here.json"))
    st = guard.status()
    assert st["configured"] is False
    assert "NOT being checked" in st["note"]
    assert guard.reason("EURUSD") == ""      # nothing loaded cannot block anything


def test_blackout_window_blocks_only_matching_currencies():
    t0 = datetime(2027, 1, 8, 13, 30, tzinfo=timezone.utc)
    guard = NewsGuard(_write([{"at": _iso(t0), "name": "US NFP", "impact": "high",
                               "currencies": ["USD"]}]), before_min=30, after_min=30)
    assert guard.blocking_event("EURUSD", t0 - timedelta(minutes=10)) is not None
    assert guard.blocking_event("XAUUSD", t0 + timedelta(minutes=20)) is not None
    assert guard.blocking_event("AUDJPY", t0) is None, "a USD event must not stop an unrelated pair"
    assert guard.blocking_event("EURUSD", t0 - timedelta(minutes=59)) is None
    assert guard.blocking_event("EURUSD", t0 + timedelta(minutes=31)) is None


def test_medium_impact_does_not_block_by_default_but_can():
    t0 = datetime(2027, 2, 1, 10, 0, tzinfo=timezone.utc)
    path = _write([{"at": _iso(t0), "name": "Medium event", "impact": "medium", "currencies": ["USD"]}])
    assert NewsGuard(path).blocking_event("EURUSD", t0) is None
    assert NewsGuard(path, block_impacts=("high", "medium")).blocking_event("EURUSD", t0) is not None


def test_symbol_scoped_event_blocks_only_that_symbol():
    t0 = datetime(2027, 3, 3, 9, 0, tzinfo=timezone.utc)
    guard = NewsGuard(_write([{"at": _iso(t0), "name": "Gold auction", "impact": "high",
                               "symbols": ["XAUUSD"]}]))
    assert guard.blocking_event("XAUUSD", t0) is not None
    assert guard.blocking_event("EURUSD", t0) is None


def test_rejection_reason_reads_like_a_sentence():
    t0 = datetime(2027, 4, 4, 12, 0, tzinfo=timezone.utc)
    guard = NewsGuard(_write([{"at": _iso(t0), "name": "FOMC", "impact": "high", "currencies": ["USD"]}]))
    reason = guard.reason("EURUSD", t0 - timedelta(minutes=5))
    assert "FOMC" in reason and "paused" in reason


def _brief(news=None):
    from trading_engine.research_brief import build_brief
    sig = NS(side=NS(value="BUY"), entry=1.0850, stop_loss=1.0830, take_profit=1.0900, symbol="EURUSD")
    snap = {"close": 1.0850, "atr": 0.0012, "atr_avg20": 0.0011, "ema50": 1.09, "ema200": 1.08,
            "macd_hist": 0.0002, "rsi": 55, "prev_high": 1.0950, "prev_low": 1.0700, "session": "London",
            "htf": {"ema50": 1.10, "ema200": 1.06}}
    info = NS(spread_points=8, point=0.00001, asset_class="forex")
    return build_brief(sig, snap, info, [], news=news)


def test_brief_says_unchecked_without_a_calendar():
    brief = _brief(None)
    row = next(c for c in brief["checks"] if c["name"].startswith("Scheduled news"))
    assert row["verdict"] == "not checked"


def test_brief_grades_a_clear_calendar_as_support():
    t0 = datetime.now(timezone.utc) + timedelta(days=3)
    guard = NewsGuard(_write([{"at": _iso(t0), "name": "Future CPI", "impact": "high", "currencies": ["USD"]}]))
    row = next(c for c in _brief(guard)["checks"] if c["name"].startswith("Scheduled news"))
    assert row["verdict"] == "supports"
    assert "Future CPI" in row["reading"]


def test_brief_turns_red_during_a_blackout():
    soon = datetime.now(timezone.utc) + timedelta(minutes=5)
    guard = NewsGuard(_write([{"at": _iso(soon), "name": "Rate decision", "impact": "high",
                               "currencies": ["USD"]}]))
    row = next(c for c in _brief(guard)["checks"] if c["name"].startswith("Scheduled news"))
    assert row["verdict"] == "against"


# --------------------------------------------------------------------------- API
@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ.setdefault("DATABASE_URL", f"sqlite:///{tmp}/news_test.db")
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


def test_news_endpoint_reports_state_and_template(client):
    r = client.get("/api/news")
    assert r.status_code == 200
    body = r.json()
    assert "configured" in body and "window_minutes" in body and "upcoming" in body
    tpl = client.get("/api/news/template")
    assert tpl.status_code == 200
    assert tpl.json()["copy_to"] == "config/events.json"


def test_news_window_is_validated(client):
    assert client.put("/api/news/window", json={"before_min": -5, "after_min": 30}).status_code == 422
    ok = client.put("/api/news/window", json={"before_min": 45, "after_min": 15})
    assert ok.status_code == 200
    assert ok.json()["window_minutes"] == [45, 15]


def test_csv_export_is_a_real_file_with_a_mode_line(client):
    r = client.get("/api/trade/export.csv")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers.get("content-disposition", "")
    text = r.text
    assert text.startswith("BOMEKI trade export")
    assert "mode" in text.splitlines()[2]
    assert "--- OPEN POSITIONS ---" in text and "--- CLOSED TRADES ---" in text
