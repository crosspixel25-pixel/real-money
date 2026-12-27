from __future__ import annotations
import time
from collections import defaultdict, deque
from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session
from .database import get_db
from .models import User, UserSession
from .security import decode_token

_BUCKETS: dict[str, deque] = defaultdict(deque)


def rate_limit(request: Request, limit_per_minute: int | None = None):
    from .config import settings
    limit = limit_per_minute or settings.rate_limit_per_minute
    if request.url.path.startswith(("/docs", "/openapi", "/health")):
        return
    client = request.client.host if request.client else "unknown"
    key = f"{client}:{request.url.path}"
    now = time.time()
    bucket = _BUCKETS[key]
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if len(bucket) >= limit:
        raise HTTPException(status_code=429, detail="rate limit exceeded")
    bucket.append(now)


def get_current_user(request: Request, authorization: str = Header(default=""),
                     db: Session = Depends(get_db)) -> User:
    token = ""
    if authorization.lower().startswith("bearer "):
        token = authorization[7:]
    else:
        token = request.cookies.get("bomeki_token", "")
    if not token:
        raise HTTPException(status_code=401, detail="missing token")
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="invalid or expired token")
    sess = db.query(UserSession).filter(UserSession.jti == payload.get("jti")).first()
    if sess and sess.revoked:
        raise HTTPException(status_code=401, detail="session revoked")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="user inactive")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="admin role required")
    return user
