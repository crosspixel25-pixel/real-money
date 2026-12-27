from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from ..deps import get_current_user, rate_limit
from ..models import User
from ..engine_service import service, sync_positions_table
from trading_engine.engine import LIVE_CONFIRMATION_PHRASE

router = APIRouter(prefix="/api/engine", tags=["engine"], dependencies=[Depends(rate_limit)])


class StartIn(BaseModel):
    mode: str | None = None
    account_id: int | None = None
    risk: dict | None = None
    instruments: list[dict] | None = None
    strategies: list[str] | None = None
    session_filter: bool | None = None
    live_confirmation: str | None = None


class ModeIn(BaseModel):
    mode: str


@router.get("/status")
def status(user: User = Depends(get_current_user)):
    return service.snapshot()


@router.get("/live-phrase")
def live_phrase(user: User = Depends(get_current_user)):
    """Surfaced so the UI can show exactly what must be typed; the phrase itself is not a secret."""
    return {"phrase": LIVE_CONFIRMATION_PHRASE}


@router.post("/start")
def start(body: StartIn, user: User = Depends(get_current_user)):
    try:
        res = service.start(mode=body.mode, risk=body.risk, instruments=body.instruments,
                            strategies=body.strategies, session_filter=body.session_filter,
                            live_phrase=body.live_confirmation, account_id=body.account_id)
        return res
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/stop")
def stop(user: User = Depends(get_current_user)):
    return service.stop()


@router.post("/cycle")
def cycle(user: User = Depends(get_current_user)):
    res = service.engine.cycle()
    snapshot = service.snapshot()
    sync_positions_table(snapshot)
    return {"result": res, "snapshot": snapshot}


@router.post("/emergency-stop")
def emergency_stop(user: User = Depends(get_current_user)):
    return service.engine.emergency_stop(f"emergency stop by {user.email}")


@router.post("/close-all")
def close_all(user: User = Depends(get_current_user)):
    return {"closed": service.engine.close_all(f"manual close-all by {user.email}")}


@router.post("/suspend")
def suspend(user: User = Depends(get_current_user)):
    return service.engine.suspend(True)


@router.post("/resume")
def resume(user: User = Depends(get_current_user)):
    return service.engine.resume()


@router.post("/authorize-live")
def authorize_live(body: dict, user: User = Depends(get_current_user)):
    phrase = str(body.get("phrase", ""))
    eng = service.engine
    ok = eng.authorize_live(phrase)
    if not ok:
        raise HTTPException(status_code=403, detail="authorization phrase does not match")
    return {"ok": True, "live_authorized": True,
            "warning": "Live orders will be sent to the broker. Risk limits remain enforced."}
