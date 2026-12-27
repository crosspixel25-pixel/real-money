"""Search → analyse → propose → confirm, exercised through the real router and the real engine.

The rules these tests protect:
  * searching never places anything (positions are untouched);
  * a proposal can be placed exactly once;
  * an expired proposal is refused (confirming a stale price is a lie about the entry);
  * a trade that the risk engine would not allow can never be forced through the confirm button.
"""
import os
import tempfile
import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/trade_test.db"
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


@pytest.fixture(scope="module")
def engine():
    from backend.app.engine_service import service
    service.ensure_started()
    assert service._engine is not None
    # stop the background loop so only the confirm endpoint can open a position: that is the whole
    # point of these tests, and a continuously trading engine would hide the difference
    eng = service._engine
    eng.stop()
    try:
        eng.close_all("test reset")          # the lifespan auto-starts the engine and may have traded
    except Exception:
        pass
    eng.open_tickets.clear()
    eng.risk.state.trades_today = 0
    eng.risk.state.realised_pnl_today = 0.0
    eng.risk.state.daily_lock_reason = ""
    eng.risk.state.suspended = False
    eng.risk.state.emergency_stop = False
    return eng


def _reset(client, headers, engine, balance=10000.0):
    """Clean book + funded practice account so each test starts from a known state."""
    client.post("/api/trade/paper-balance", json={"balance": balance}, headers=headers)
    try:
        engine.close_all("test reset")
    except Exception:
        pass
    engine.open_tickets.clear()
    engine.risk.state.trades_today = 0
    engine.risk.state.realised_pnl_today = 0.0
    engine.risk.state.daily_lock_reason = ""
    engine.risk.state.suspended = False
    engine.risk.state.emergency_stop = False


def _permissive(engine):
    """Relax only the *context* gates (AI filter, spread cap) so the confirm mechanics can be tested.

    The risk engine itself is never relaxed: risk.rules still decide the size, and the
    'rechecks risk' test proves a suspended engine refuses the confirmation.
    """
    import contextlib

    @contextlib.contextmanager
    def ctx():
        cfg = engine.instruments.enabled()[0]
        old_ai, old_spread = engine.cfg.ai_filter_enabled, cfg.max_spread_points
        engine.cfg.ai_filter_enabled = False
        cfg.max_spread_points = 100_000
        try:
            yield
        finally:
            engine.cfg.ai_filter_enabled = old_ai
            cfg.max_spread_points = old_spread

    return ctx()


def _inject(engine, symbol=None, ttl=180.0):
    """Put a fully-formed proposal into the engine, exactly as propose_trade would."""
    from trading_engine.models import Side, Signal

    sym = symbol or engine.instruments.enabled()[0].symbol
    tick = engine.broker.tick(sym)
    entry = float(tick.get("ask") or tick.get("last") or 1.0)
    sig = Signal(symbol=sym, side=Side.BUY, strategy="manual-test", timeframe="M15",
                 entry=entry, stop_loss=entry * 0.98, take_profit=entry * 1.04,
                 quality=80.0, reasons=["test setup"])
    info = engine._info(sym)
    acct = engine.broker.account()
    decision = engine.risk.validate(sig, acct, info, engine.broker.positions(),
                                    max_spread_points=10_000)
    if not decision.allowed:
        pytest.skip(f"test setup cannot be sized on this account: {decision.reason}")
    sig.volume, sig.risk_amount = decision.volume, decision.risk_amount
    now = time.time()
    pid = f"test{int(now * 1000) % 10**8}"
    engine._proposals[pid] = {
        "proposal": {"id": pid, "symbol": sym, "side": "BUY", "volume": decision.volume,
                     "expires_at": now + ttl, "created_at": "", "strategy": "manual-test",
                     "entry": entry, "stop_loss": sig.stop_loss, "take_profit": sig.take_profit,
                     "quality": 80.0, "risk_amount": decision.risk_amount, "risk_pct": 0.25,
                     "risk_reward": round(abs(sig.take_profit - entry) / max(1e-12, abs(entry - sig.stop_loss)), 2),
                     "reward_amount": round(abs(sig.take_profit - entry) / max(1e-12, abs(entry - sig.stop_loss)) * decision.risk_amount, 2),
                     "equity": acct.equity, "venue": engine.broker.name},
        "sig": sig, "snap": {"close": entry}, "cfg": engine.instruments.enabled()[0],
        "created": now, "expires": now + ttl, "used": False,
    }
    return pid, decision


# ------------------------------------------------------------------ search
def test_search_requires_auth(client):
    assert client.post("/api/trade/proposal").status_code in (401, 403)


def test_search_returns_a_decision_without_placing_anything(client, headers, engine):
    # requesting the engine fixture stops the background loop, so a position can only come from
    # an endpoint that actually places orders — which is exactly what this test rules out
    _reset(client, headers, engine)
    before = len(client.get("/api/positions", headers=headers).json())
    r = client.post("/api/trade/proposal", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert "ok" in body and "scanned" in body and "rejected" in body
    assert body["scanned"] > 0, "the search must actually look at markets"
    assert body["ok"] is True or body["reason"], "a failed search must always explain itself"
    after = len(client.get("/api/positions", headers=headers).json())
    assert before == after, "searching must never open a position"


def test_a_proposal_carries_everything_a_human_needs_to_decide(client, headers, engine):
    _reset(client, headers, engine)
    pid, _ = _inject(engine)
    listed = client.get("/api/trade/pending", headers=headers).json()["proposals"]
    client.post("/api/trade/cancel", json={"id": pid}, headers=headers)
    p = next(x for x in listed if x["id"] == pid)
    for key in ("id", "symbol", "side", "entry", "stop_loss", "take_profit", "volume",
                "risk_amount", "risk_pct", "risk_reward", "expires_at", "quality", "venue"):
        assert key in p, f"proposal missing {key}"
    assert p["risk_reward"] > 0
    assert p["expires_at"] > time.time(), "a proposal must have a future expiry"
    assert p["risk_amount"] > 0 and p["risk_pct"] <= 2.0, "risk per trade must stay within policy"


def test_pending_lists_the_live_proposal(client, headers, engine):
    _reset(client, headers, engine)
    pid, _ = _inject(engine)
    listed = client.get("/api/trade/pending", headers=headers).json()["proposals"]
    assert any(p["id"] == pid for p in listed)
    client.post("/api/trade/cancel", json={"id": pid}, headers=headers)


# ------------------------------------------------------------------ confirm
def test_confirm_places_the_trade_once(client, headers, engine):
    _reset(client, headers, engine)
    with _permissive(engine):
        pid, decision = _inject(engine)
        before = len(client.get("/api/positions", headers=headers).json())
        r = client.post("/api/trade/confirm", json={"id": pid}, headers=headers).json()
    assert r["ok"] is True, r
    after = len(client.get("/api/positions", headers=headers).json())
    assert after == before + 1, "confirming must open exactly one position"
    assert r["symbol"] and r["volume"] > 0
    assert "stop" in r["message"].lower()

    again = client.post("/api/trade/confirm", json={"id": pid}, headers=headers).json()
    assert again["ok"] is False and "already" in again["reason"].lower()


def test_unknown_proposal_is_refused(client, headers):
    r = client.post("/api/trade/confirm", json={"id": "doesnotexist"}, headers=headers).json()
    assert r["ok"] is False
    assert "no longer exists" in r["reason"]


def test_expired_proposal_is_refused(client, headers, engine):
    _reset(client, headers, engine)
    pid, _ = _inject(engine, ttl=-5)
    r = client.post("/api/trade/confirm", json={"id": pid}, headers=headers).json()
    assert r["ok"] is False
    assert "expired" in r["reason"].lower()


def test_cancel_prevents_execution(client, headers, engine):
    _reset(client, headers, engine)
    pid, _ = _inject(engine)
    assert client.post("/api/trade/cancel", json={"id": pid}, headers=headers).json()["cancelled"] is True
    r = client.post("/api/trade/confirm", json={"id": pid}, headers=headers).json()
    assert r["ok"] is False


def test_confirm_rechecks_risk_and_cannot_bypass_it(client, headers, engine):
    """A proposal made when risk was allowed must still be refused if limits are now hit."""
    _reset(client, headers, engine)
    pid, _ = _inject(engine)
    engine.risk.state.suspended = True
    try:
        r = client.post("/api/trade/confirm", json={"id": pid}, headers=headers).json()
    finally:
        engine.risk.state.suspended = False
    assert r["ok"] is False, "a suspended engine must refuse a confirmation"
    assert r["reason"]


# ------------------------------------------------------------------ practice balance
def test_practice_balance_is_only_for_practice_accounts(client, headers):
    r = client.post("/api/trade/paper-balance", json={"balance": 10000}, headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["balance_after"] == 10000
    assert "practice money" in body["note"]
    assert "baseline restarted" in body["note"]

    rejected = client.post("/api/trade/paper-balance", json={"balance": -5}, headers=headers)
    assert rejected.status_code == 422


def test_bot_holds_new_entries_while_a_human_decides(client, headers, engine):
    """The autonomous loop must not take the free slot while a proposal is on screen."""
    _reset(client, headers, engine)
    with _permissive(engine):
        pid, _ = _inject(engine)
    engine._user_review_until = time.time() + 60      # as propose_trade sets it
    try:
        before = len(client.get("/api/positions", headers=headers).json())
        engine.cycle()
        after = len(client.get("/api/positions", headers=headers).json())
    finally:
        client.post("/api/trade/cancel", json={"id": pid}, headers=headers)
    assert after == before, "a cycle during review must not open a position"
    assert engine._user_review_until == 0.0, "cancelling must release the review window"
