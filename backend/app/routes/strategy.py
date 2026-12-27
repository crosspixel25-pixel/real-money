"""Strategy routes: the core allocator, its order preview, its evidence, and the registry.

All read-only endpoints are safe to poll. The only endpoint that can place anything is
``POST /api/strategy/core/rebalance`` and it defaults to a dry run.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..core_service import get_core_service
from ..deps import get_current_user, rate_limit
from ..engine_service import service
from ..models import User

router = APIRouter(prefix="/api/strategy", tags=["strategy"], dependencies=[Depends(rate_limit)])


class RebalanceIn(BaseModel):
    dry_run: bool = True


@router.get("/registry")
def registry(user: User = Depends(get_current_user)):
    """Every strategy family and its measured verdict — including the ones that failed."""
    return get_core_service(service).reference()["strategies"]


@router.get("/evidence")
def evidence(user: User = Depends(get_current_user)):
    """Frozen research numbers, reproduced by research/run_validation.py."""
    return get_core_service(service).reference()["evidence"]


@router.get("/core")
def core_allocation(user: User = Depends(get_current_user)):
    try:
        return get_core_service(service).allocation()
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/core/orders")
def core_orders(equity: float | None = Query(None, gt=0),
                user: User = Depends(get_current_user)):
    return get_core_service(service).orders(equity=equity)


@router.get("/core/equity-curve")
def core_curve(start: str = Query("2018-01-01"),
               cost_bps: float = Query(20.0, ge=0, le=200),
               user: User = Depends(get_current_user)):
    return {"start": start, "cost_bps": cost_bps,
            "curve": get_core_service(service).curve(start, cost_bps)}


@router.post("/core/rebalance")
def core_rebalance(body: RebalanceIn | None = None, user: User = Depends(get_current_user)):
    """Preview or place the monthly rebalance on the selected account."""
    dry = True if body is None else body.dry_run
    res = get_core_service(service).rebalance(dry_run=dry)
    if not res.get("ok") and res.get("error"):
        raise HTTPException(status_code=409, detail=res["error"])
    return res
