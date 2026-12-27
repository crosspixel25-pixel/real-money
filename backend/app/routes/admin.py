from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user, require_admin, rate_limit
from ..models import AuditLog, RiskConfig, User
from ..engine_service import service

router = APIRouter(prefix="/api", tags=["admin"], dependencies=[Depends(rate_limit)])


@router.put("/settings/risk")
def update_risk(payload: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cfg = db.query(RiskConfig).filter(RiskConfig.user_id == user.id, RiskConfig.active == True).first()  # noqa: E712
    if not cfg:
        cfg = RiskConfig(user_id=user.id); db.add(cfg)
    allowed = ("risk_per_trade_pct", "max_daily_loss_pct", "max_open_positions", "max_trades_per_day",
               "max_drawdown_pct", "min_risk_reward", "require_stop_loss")
    for k in allowed:
        if k in payload:
            setattr(cfg, k, payload[k])
    db.commit()
    applied = "restart the engine for changes to take effect" if service._engine and service._engine.running else "ready"
    return {"ok": True, "risk_config": {k: getattr(cfg, k) for k in allowed}, "note": applied}


@router.get("/audit")
def audit(limit: int = 100, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.id.desc()).limit(limit).all()
    return [{"user_id": r.user_id, "action": r.action, "ip": r.ip,
             "time": r.created_at.isoformat() if r.created_at else ""} for r in rows]


@router.get("/users")
def users(user: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(User).all()
    return [{"id": r.id, "email": r.email, "role": r.role, "active": r.is_active,
             "live_allowed": r.live_trading_allowed} for r in rows]


@router.post("/users/{user_id}/allow-live")
def allow_live(user_id: int, allow: bool = True, admin: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u: return {"ok": False, "detail": "not found"}
    u.live_trading_allowed = allow
    db.commit()
    return {"ok": True, "user_id": user_id, "live_trading_allowed": allow}


@router.get("/feasibility")
def feasibility():
    """Shows, per instrument, whether the broker minimum lot fits inside the risk budget.
    On a sub-$100 account this is often the binding constraint - by design the bot skips
    those trades instead of oversizing."""
    snap = service.snapshot()
    risk = snap.get("risk", {})
    acct = snap.get("account", {})
    equity = acct.get("equity") or 0.0
    budget = equity * (risk.get("risk_per_trade_pct", 0.25) / 100.0)
    out = []
    try:
        eng = service.engine
        for cfg in eng.instruments.enabled():
            info = eng._info(cfg.symbol)
            if info is None: continue
            df = eng.broker.rates(cfg.symbol, cfg.timeframe, 200)
            atr = 0.0
            if df is not None and len(df):
                from trading_engine.indicators import atr as atr_fn
                atr = float(atr_fn(df).iloc[-1])
            sl_dist = atr * cfg.atr_multiplier_sl
            risk_per_lot = (sl_dist / info.tick_size) * info.tick_value if info.tick_size else 0
            min_lot_risk = risk_per_lot * info.volume_min
            out.append({"symbol": cfg.symbol, "atr": round(atr, info.digits), "sl_distance": round(sl_dist, info.digits),
                        "risk_per_lot": round(risk_per_lot, 2), "min_lot": info.volume_min,
                        "min_lot_risk": round(min_lot_risk, 4), "budget": round(budget, 4),
                        "feasible": bool(risk_per_lot and info.volume_min * risk_per_lot <= budget + 1e-9),
                        "suggested_volume": round((budget / risk_per_lot), 6) if risk_per_lot else 0})
    except Exception as e:
        return {"error": str(e), "hint": "start the engine first"}
    return {"equity": equity, "risk_budget": round(budget, 4), "instruments": out,
            "note": "If min_lot_risk > budget the bot refuses the trade - use a cent/micro account or lower-lot broker."}
