"""Trading session detection (UTC based)."""
from datetime import datetime, timezone
SESSIONS = {
    "sydney":   (21, 6),
    "tokyo":    (0, 9),
    "london":   (7, 16),
    "new_york": (12, 21),
}
def current_session(now=None):
    now = now or datetime.now(timezone.utc)
    if now.weekday() >= 5:
        return "closed"
    h = now.hour
    active=[]
    for name,(start,end) in SESSIONS.items():
        inside = (start <= h < end) if start < end else (h >= start or h < end)
        if inside: active.append(name)
    return "+".join(active) if active else "closed"

def session_open(sessions, now=None):
    s = current_session(now)
    if s == "closed": return False
    return any(x in s.split("+") for x in sessions) if sessions else True


def is_market_open(sessions, asset_class="forex", now=None):
    """Crypto CFDs / spot pairs trade 24/7; everything else respects session windows."""
    if (asset_class or "").lower() == "crypto":
        return True
    return session_open(sessions, now)
