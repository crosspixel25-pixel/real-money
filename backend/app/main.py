"""BOMEKI AI TRADING BOT - FastAPI application entry point."""
from __future__ import annotations
import asyncio, logging, os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import settings
from .database import init_db
from .engine_service import service, sync_positions_table
from .routes import (accounts, admin, analysis, auth, backtest, engine, market, mt5, news, preview,
                     settings as settings_routes, strategy, trade)
from .security import decode_token

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
log = logging.getLogger("bomeki.api")


async def _position_sync_loop():
    while True:
        try:
            await asyncio.sleep(10)
            if service._engine and service._engine.running:
                sync_positions_table(service.snapshot())
        except Exception:
            log.exception("position sync loop error")


def seed_demo_user():
    """Creates the documented demo login on first boot. Disabled by SEED_DEMO_USER=false."""
    import os
    if os.getenv("SEED_DEMO_USER", "true").lower() not in ("1", "true", "yes"):
        return
    from .database import SessionLocal
    from .models import RiskConfig, User
    from .security import hash_password
    from .config import settings as s
    email = os.getenv("DEMO_EMAIL", "demo@bomeki.ai").lower()
    password = os.getenv("DEMO_PASSWORD", "demo-password-123")
    with SessionLocal() as db:
        if db.query(User).filter(User.email == email).first():
            return
        u = User(email=email, password_hash=hash_password(password), full_name="Demo Trader", role="admin")
        db.add(u); db.flush()
        db.add(RiskConfig(user_id=u.id, name="default", risk_per_trade_pct=s.risk_per_trade_pct,
                          max_daily_loss_pct=s.max_daily_loss_pct, max_open_positions=s.max_open_positions,
                          max_trades_per_day=s.max_trades_per_day, max_drawdown_pct=s.max_drawdown_pct,
                          min_risk_reward=s.min_risk_reward))
        db.commit()
        log.info("seeded demo user %s", email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_demo_user()
    service.bind_loop(asyncio.get_running_loop())
    service.ensure_started()
    task = asyncio.create_task(_position_sync_loop())
    yield
    task.cancel()
    service.stop()


app = FastAPI(title=settings.app_name, version="1.0.0",
              description="Automated multi-market trading platform for MetaTrader 5.",
              lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins or ["*"],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, accounts.router, engine.router, market.router, backtest.router,
          strategy.router, trade.router, preview.router, news.router, admin.router,
          analysis.router, mt5.router, settings_routes.router):
    app.include_router(r)


@app.get("/health")
def health():
    snap = service.snapshot()
    return {"status": "ok", "app": settings.app_name, "env": settings.env,
            "mode": snap.get("mode"), "broker": snap.get("broker"),
            "simulated": snap.get("simulated"), "live_authorized": snap.get("live_authorized")}


@app.get("/")
def root():
    return {"app": settings.app_name, "docs": "/docs", "health": "/health",
            "warning": "Trading involves substantial risk of loss. Default mode is PAPER. "
                       "Live trading requires explicit authorization."}


@app.websocket("/ws/dashboard")
async def dashboard_ws(websocket: WebSocket, token: str = ""):
    payload = decode_token(token) if token else None
    if not payload:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    queue = service.subscribe()
    try:
        await websocket.send_json({"type": "snapshot", "payload": service.snapshot()})
        while True:
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=5.0)
                await websocket.send_json(msg)
            except asyncio.TimeoutError:
                await websocket.send_json({"type": "heartbeat", "payload": service.snapshot().get("health", {})})
    except WebSocketDisconnect:
        pass
    finally:
        service.unsubscribe(queue)
