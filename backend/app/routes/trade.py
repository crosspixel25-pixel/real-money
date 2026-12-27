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
