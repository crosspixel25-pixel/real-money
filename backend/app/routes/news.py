"""Scheduled-event blackout: what the engine is protecting you from right now.

Two endpoints, deliberately small:

* `GET /api/news` — the guard's state: is an event blocking anything, what is next, and is the
  calendar even configured? A copy with no `config/events.json` says **not configured**; it never
  pretends the world is calm.
* `PUT /api/news/window` — change how wide the protected window is, in minutes before/after.

The calendar itself is a file the owner maintains (`config/events.json`, format in
`documentation/NEWS_GUARD.md`) — the app does not invent event times, and does not silently swallow a
bad row: a row without a timezone is reported back with the reason.
"""
from __future__ import annotations

import json
import os

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..deps import get_current_user, rate_limit
from ..models import AuditLog, User
from ..database import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/news", tags=["news"],
                   dependencies=[Depends(rate_limit), Depends(get_current_user)])


class WindowIn(BaseModel):
    before_min: int = Field(default=30, ge=0, le=240)
    after_min: int = Field(default=30, ge=0, le=240)


def _guard():
    from ..engine_service import service
    engine = getattr(service, "_engine", None)
    if engine is None:
        raise HTTPException(status_code=409, detail="the engine is not running yet, so there is no calendar to report")
    engine.news.reload_if_changed()
    return engine.news


@router.get("")
def news_status():
    guard = _guard()
    status = guard.status()
    status["upcoming"] = guard.upcoming(limit=20)
    return status


@router.put("/window")
def set_window(body: WindowIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from datetime import timedelta

    guard = _guard()
    guard.before = timedelta(minutes=body.before_min)
    guard.after = timedelta(minutes=body.after_min)
    db.add(AuditLog(user_id=user.id, action="news_window_changed",
                    detail={"before_min": body.before_min, "after_min": body.after_min}))
    db.commit()
    return {"ok": True, **guard.status()}


@router.get("/template")
def template():
    """The exact file to copy when the owner wants the guard to start protecting them."""
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    example = os.path.join(here, "config", "events.example.json")
    try:
        with open(example, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
    except Exception:
        payload = {"events": []}
    return {"copy_to": "config/events.json",
            "format": "ISO-8601 with a timezone; impact = high|medium|low; currencies or symbols scope it",
            "example": payload}
