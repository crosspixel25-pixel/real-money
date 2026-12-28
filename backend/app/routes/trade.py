"""Search → analyse → propose → confirm.

The flow a beginner asked for: one button that looks at every market, runs the strategies, the AI
filter and the risk engine, and then **waits for a human decision**. Nothing is executed by the
proposal call; the order only goes out when ``/api/trade/confirm`` is called with the proposal id,
and the engine re-validates price, risk and duplicate protection at that moment.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..deps import get_current_user, rate_limit
from ..engine_service import service
from ..models import User

router = APIRouter(prefix="/api/trade", tags=["trade"], dependencies=[Depends(rate_limit)])


class ConfirmIn(BaseModel):
    id: str = Field(min_length=4, max_length=40)


class PaperBalanceIn(BaseModel):
    balance: float = Field(gt=0, le=1_000_000)


def _engine():
    engine = service._engine
    if engine is None:
        service.ensure_started()
        engine = service._engine
    if engine is None:
        raise HTTPException(status_code=503, detail="the engine is not running")
    return engine


@router.post("/proposal")
def proposal(user: User = Depends(get_current_user)):
    """Scan, filter, size — and return the single best trade without placing anything."""
    engine = _engine()
    try:
        res = engine.propose_trade()
    except Exception as e:  # never leak a stack trace to the UI
        raise HTTPException(status_code=500, detail=f"the search failed: {e}")
    venue = (res.get("proposal") or {}).get("venue") or getattr(engine.broker, "name", "paper")
    res["live"] = str(getattr(engine.broker.account(), "mode", "paper")).lower() == "live"
    res["live_authorized"] = bool(getattr(engine, "live_authorized", False))
    res["venue"] = venue
    if res.get("ok"):
        service._log("info", "trade", f"proposed {res['proposal']['side']} {res['proposal']['symbol']} "
                                    f"(quality {res['proposal']['quality']}) awaiting confirmation")
    return res


@router.post("/confirm")
def confirm(body: ConfirmIn, user: User = Depends(get_current_user)):
    engine = _engine()
    mode = str(getattr(engine.broker.account(), "mode", "paper")).lower()
    if mode == "live" and not getattr(engine, "live_authorized", False):
        raise HTTPException(status_code=409,
                           detail="this is a live account and it is not authorised: type the confirmation phrase first")
    res = engine.confirm_trade(body.id)
    if res.get("ok"):
        service._log("info", "trade", f"confirmed by {user.email}: {res.get('message')}",
                     {"ticket": res.get("ticket")})
    else:
        service._log("warning", "trade", f"confirmation refused: {res.get('reason')}")
    return res


@router.post("/cancel")
def cancel(body: ConfirmIn, user: User = Depends(get_current_user)):
    engine = _engine()
    return engine.cancel_trade(body.id)


@router.get("/pending")
def pending(user: User = Depends(get_current_user)):
    engine = _engine()
    return {"proposals": engine.pending_proposals()}


@router.post("/paper-balance")
def paper_balance(body: PaperBalanceIn, user: User = Depends(get_current_user)):
    """Reset practice capital so the smallest legal position can fit inside the risk budget.

    Only ever available on a simulated account: on a real venue there is nothing to reset, and
    risk per trade stays a fixed percentage, so this can never increase the risk of one trade.
    """
    engine = _engine()
    broker = engine.broker
    if not hasattr(broker, "set_balance"):
        raise HTTPException(status_code=409, detail="this account is not a practice account")
    if str(getattr(broker.account(), "mode", "paper")).lower() == "live":
        raise HTTPException(status_code=409, detail="refusing to change the balance of a live account")
    res = broker.set_balance(body.balance)
    # a capital reset restarts today's P&L baseline, otherwise the dashboard would report the top-up
    # itself as profit
    try:
        equity = float(broker.account().equity)
        engine.risk.state.day_start_equity = equity
        engine.risk.state.realised_pnl_today = 0.0
        engine.risk.state.daily_lock_reason = ""
    except Exception:
        pass
    service._log("info", "trade", f"practice balance reset to ${res['balance_after']:.2f} by {user.email}")
    res["note"] = res["note"] + "; today's profit/loss baseline restarted"
    return res


@router.get("/export.csv")
def export_trades_csv(user: User = Depends(get_current_user)):
    """Every trade this engine knows about, as a spreadsheet — the audit trail in one file.

    Open positions and closed trades are exported together with a header block that states the mode,
    the venue and the moment of export, so a file can never be mistaken for a different run later.
    """
    import csv
    import io
    from datetime import datetime, timezone
    from fastapi.responses import StreamingResponse
    from ..engine_service import service

    engine = getattr(service, "_engine", None)
    if engine is None:
        raise HTTPException(status_code=409, detail="the engine has not started yet, so there is nothing to export")
    snap = engine.snapshot()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["BOMEKI trade export"])
    w.writerow(["exported_at", datetime.now(timezone.utc).isoformat(timespec="seconds")])
    w.writerow(["mode", snap.get("mode"), "venue", snap.get("broker"), "equity", snap.get("account", {}).get("equity")])
    w.writerow(["note", "practice/simulated data unless mode=live; win rate and PnL come from this engine's own records"])
    w.writerow([])
    w.writerow(["--- OPEN POSITIONS ---"])
    w.writerow(["ticket", "symbol", "side", "volume", "entry", "current", "stop_loss", "take_profit",
                "profit", "risk_amount", "rr", "opened_at"])
    for p_ in snap.get("positions", []):
        w.writerow([p_.get("ticket"), p_.get("symbol"), p_.get("side"), p_.get("volume"), p_.get("entry_price"),
                    p_.get("current_price"), p_.get("stop_loss"), p_.get("take_profit"), p_.get("profit"),
                    p_.get("risk_amount"), p_.get("rr"), p_.get("opened_at")])
    w.writerow([])
    w.writerow(["--- CLOSED TRADES ---"])
    w.writerow(["ticket", "symbol", "side", "volume", "entry", "exit", "profit", "opened_at", "closed_at", "reason"])
    for c in snap.get("closed_trades", []):
        w.writerow([c.get("ticket"), c.get("symbol"), c.get("side"), c.get("volume"), c.get("open_price") or c.get("entry_price"),
                    c.get("close_price") or c.get("exit_price"), c.get("profit"), c.get("opened_at"),
                    c.get("closed_at"), c.get("reason") or c.get("comment")])
    perf = snap.get("performance", {})
    w.writerow([])
    w.writerow(["--- SUMMARY (this engine's records) ---"])
    for k in ("trades", "wins", "losses", "win_rate", "total_profit", "profit_factor", "avg_win", "avg_loss", "expectancy"):
        if k in perf:
            w.writerow([k, perf[k]])
    data = buf.getvalue()
    headers = {"Content-Disposition": f'attachment; filename="bomeki-trades-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}.csv"'}
    return StreamingResponse(iter([data]), media_type="text/csv", headers=headers)
