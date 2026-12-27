from __future__ import annotations
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user, rate_limit
from ..models import ClosedPosition, Order, SystemLog, TradingSignal, User
from ..engine_service import service

router = APIRouter(prefix="/api", tags=["market"], dependencies=[Depends(rate_limit), Depends(get_current_user)])


@router.get("/dashboard")
def dashboard():
    snap = service.snapshot()
    return snap


@router.get("/markets")
def markets():
    return service.snapshot().get("markets", [])


@router.get("/positions")
def positions():
    return service.snapshot().get("positions", [])


@router.get("/signals")
def signals(limit: int = Query(50, le=500), db: Session = Depends(get_db)):
    live = service.snapshot().get("signals", [])
    if live: return live[:limit]
    rows = db.query(TradingSignal).order_by(TradingSignal.id.desc()).limit(limit).all()
    return [{"symbol": r.symbol, "side": r.side, "strategy": r.strategy, "quality": r.quality,
             "status": r.status, "rejection_reason": r.rejection_reason, "entry": r.entry,
             "stop_loss": r.stop_loss, "take_profit": r.take_profit, "risk_reward": r.risk_reward,
             "created_at": r.created_at.isoformat() if r.created_at else ""} for r in rows]


@router.get("/orders")
def orders(limit: int = Query(50, le=500), db: Session = Depends(get_db)):
    live = service.snapshot().get("orders", [])
    if live: return live[:limit]
    rows = db.query(Order).order_by(Order.id.desc()).limit(limit).all()
    return [{"ticket": r.ticket, "symbol": r.symbol, "side": r.side, "volume": r.volume, "price": r.price,
             "ok": r.ok, "retcode": r.retcode, "message": r.message,
             "time": r.created_at.isoformat() if r.created_at else ""} for r in rows]


@router.get("/performance")
def performance(db: Session = Depends(get_db)):
    snap = service.snapshot()
    perf = snap.get("performance", {})
    if not perf.get("trades"):
        rows = db.query(ClosedPosition).order_by(ClosedPosition.id.desc()).limit(500).all()
        perf["db_trades"] = [{"symbol": r.symbol, "side": r.side, "profit": r.profit, "strategy": r.strategy,
                              "closed_at": r.closed_at.isoformat() if r.closed_at else ""} for r in rows]
    return {"performance": perf, "equity_curve": snap.get("equity_curve", []),
            "closed_trades": snap.get("closed_trades", [])}


@router.get("/logs")
def logs(limit: int = Query(100, le=1000), db: Session = Depends(get_db)):
    rows = db.query(SystemLog).order_by(SystemLog.id.desc()).limit(limit).all()
    return [{"level": r.level, "source": r.source, "message": r.message,
             "time": r.created_at.isoformat() if r.created_at else ""} for r in rows]


@router.get("/health")
def health():
    snap = service.snapshot()
    return {"ok": True, "engine": snap.get("health", {}), "mode": snap.get("mode"),
            "broker": snap.get("broker"), "data_source": snap.get("data_source"),
            "simulated": snap.get("simulated"), "live_authorized": snap.get("live_authorized")}


@router.get("/instruments")
def instruments():
    return service.snapshot().get("config", {}).get("instruments", [])
