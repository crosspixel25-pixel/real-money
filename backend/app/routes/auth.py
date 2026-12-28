from __future__ import annotations
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
from ..database import get_db
from ..deps import get_current_user
from ..models import AuditLog, BrokerAccount, RiskConfig, User, UserSession
from ..security import create_access_token, hash_password, verify_password
from ..config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, description="minimum 10 characters")
    full_name: str = ""


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class PasscodeIn(BaseModel):
    password: str = Field(min_length=1, description="the single personal password")


class BrokerIn(BaseModel):
    label: str = "MT5 Demo"
    broker: str = ""
    server: str = ""
    login: int = 0
    password: str = ""
    terminal_path: str = ""
    account_type: str = "demo"


def audit(db, user_id, action, request=None, detail=None):
    db.add(AuditLog(user_id=user_id, action=action, ip=request.client.host if request and request.client else "",
                    user_agent=(request.headers.get("user-agent", "")[:250] if request else ""), detail=detail or {}))


def _personal_user(db: Session) -> User:
    """The one human this installation is for: the first admin account, created on demand.

    Personal mode is not a second auth system — it is the same account and the same token, reached
    with a password instead of an email. Risk settings, positions and history all stay attached to
    this user, so nothing starts over when the login method changes."""
    user = (db.query(User).filter(User.role == "admin").order_by(User.id.asc()).first()
            or db.query(User).order_by(User.id.asc()).first())
    if user:
        return user
    user = User(email=settings.personal_email.lower(), password_hash=hash_password(secrets.token_urlsafe(24)),
                full_name="Owner", role="admin")
    db.add(user); db.flush()
    db.add(RiskConfig(user_id=user.id, name="default",
                      risk_per_trade_pct=settings.risk_per_trade_pct,
                      max_daily_loss_pct=settings.max_daily_loss_pct,
                      max_open_positions=settings.max_open_positions,
                      max_trades_per_day=settings.max_trades_per_day,
                      max_drawdown_pct=settings.max_drawdown_pct,
                      min_risk_reward=settings.min_risk_reward))
    db.flush()
    return user


@router.get("/mode")
def auth_mode():
    """Tells the login screen what to ask for. Public on purpose: no account data, just the shape."""
    return {
        "personal": settings.personal_mode,
        "requires": "password" if settings.personal_mode else "email+password",
        "registration": (not settings.personal_mode) and settings.allow_registration,
        "note": ("Personal installation: one password, no email, no sign-up."
                 if settings.personal_mode else "Multi-user installation: email and password."),
    }


@router.post("/passcode")
def passcode_login(body: PasscodeIn, request: Request, db: Session = Depends(get_db)):
    """Sign in with the single password. Same account, same token as /login."""
    if not settings.personal_mode:
        raise HTTPException(status_code=404, detail="personal mode is off; use /api/auth/login")
    ok = secrets.compare_digest(body.password.strip(), settings.app_passcode)
    if not ok:
        audit(db, 0, "passcode_failed", request); db.commit()
        raise HTTPException(status_code=401, detail="that password is not right")
    user = _personal_user(db)
    token, jti, exp = create_access_token(user.id)
    db.add(UserSession(user_id=user.id, jti=jti, ip=request.client.host if request.client else "",
                       expires_at=exp))
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user.id, "passcode_login", request)
    db.commit()
    return {"access_token": token, "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "role": user.role,
                     "live_trading_allowed": user.live_trading_allowed}}


@router.post("/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    if not settings.allow_registration:
        raise HTTPException(status_code=403, detail="registration disabled")
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=409, detail="email already registered")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), full_name=body.full_name)
    db.add(user); db.flush()
    db.add(RiskConfig(user_id=user.id, name="default",
                      risk_per_trade_pct=settings.risk_per_trade_pct,
                      max_daily_loss_pct=settings.max_daily_loss_pct,
                      max_open_positions=settings.max_open_positions,
                      max_trades_per_day=settings.max_trades_per_day,
                      max_drawdown_pct=settings.max_drawdown_pct,
                      min_risk_reward=settings.min_risk_reward))
    audit(db, user.id, "register", request)
    db.commit()
    token, jti, exp = create_access_token(user.id)
    db.add(UserSession(user_id=user.id, jti=jti, ip=request.client.host if request.client else "", expires_at=exp))
    db.commit()
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email,
            "role": user.role, "live_trading_allowed": user.live_trading_allowed}}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        audit(db, user.id if user else 0, "login_failed", request, {"email": body.email}); db.commit()
        raise HTTPException(status_code=401, detail="invalid credentials")
    token, jti, exp = create_access_token(user.id)
    db.add(UserSession(user_id=user.id, jti=jti, ip=request.client.host if request.client else "", expires_at=exp))
    user.last_login_at = datetime.now(timezone.utc)
    audit(db, user.id, "login", request)
    db.commit()
    return {"access_token": token, "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "role": user.role,
                     "live_trading_allowed": user.live_trading_allowed}}


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    token = request.headers.get("authorization", "")[7:]
    from ..security import decode_token
    payload = decode_token(token) or {}
    sess = db.query(UserSession).filter(UserSession.jti == payload.get("jti")).first()
    if sess: sess.revoked = True
    audit(db, user.id, "logout", request)
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    risk = db.query(RiskConfig).filter(RiskConfig.user_id == user.id, RiskConfig.active == True).first()  # noqa: E712
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "role": user.role,
            "live_trading_allowed": user.live_trading_allowed,
            # columns.keys() yields names, not objects — this used to raise AttributeError whenever a
            # user actually had a risk config, so /api/auth/me 500'd for every real account
            "risk_config": {name: getattr(risk, name) for name in RiskConfig.__table__.columns.keys()
                            if name not in ("id", "user_id", "updated_at")} if risk else None}


@router.post("/broker")
def add_broker(body: BrokerIn, request: Request, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    from ..security import encrypt_secret
    acct = BrokerAccount(user_id=user.id, label=body.label, broker=body.broker, server=body.server,
                         login=body.login, credentials_enc=encrypt_secret(body.password),
                         terminal_path=body.terminal_path, account_type=body.account_type)
    db.add(acct)
    audit(db, user.id, "broker_added", request, {"server": body.server, "login": body.login})
    db.commit()
    return {"ok": True, "id": acct.id, "note": "credentials stored encrypted; never returned to the frontend"}


@router.get("/brokers")
def list_brokers(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(BrokerAccount).filter(BrokerAccount.user_id == user.id).all()
    return [{"id": r.id, "label": r.label, "broker": r.broker, "server": r.server, "login": r.login,
             "account_type": r.account_type, "is_active": r.is_active} for r in rows]
