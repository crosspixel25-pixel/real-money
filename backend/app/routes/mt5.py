"""MetaTrader 5 terminal status — what this host can and cannot do, stated plainly.

The MT5 Python package only exists on Windows, so on a Linux/macOS host there is no terminal to talk
to. This endpoint reports exactly that instead of pretending, and on Windows it reports the terminal's
own build, path and connection state.
"""
from __future__ import annotations

import os
import platform
import shutil

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, rate_limit
from ..models import BrokerAccount, User

router = APIRouter(prefix="/api/mt5", tags=["mt5"],
                   dependencies=[Depends(rate_limit), Depends(get_current_user)])

WINDOWS_HINTS = [
    r"C:\Program Files\MetaTrader 5\terminal64.exe",
    r"C:\Program Files\MetaTrader 5\terminal.exe",
    r"C:\Program Files (x86)\MetaTrader 5\terminal.exe",
]


def _terminal_probe() -> dict:
    """Ask the local terminal what it is. Never raises: every failure becomes a sentence."""
    try:
        from trading_engine.execution.mt5_broker import MT5_AVAILABLE
    except Exception as e:
        return {"package_installed": False, "reason": f"could not import the MT5 adapter: {e}"}
    if not MT5_AVAILABLE:
        return {"package_installed": False,
                "reason": "the MetaTrader5 Python package is not installed on this host — it is Windows-only"}
    try:
        import MetaTrader5 as mt5  # type: ignore
        if not mt5.initialize():
            return {"package_installed": True, "initialized": False,
                    "reason": f"the terminal is installed but did not start: {mt5.last_error()}",
                    "hint": "open MetaTrader 5 manually once, log in, and tick Tools → Options → Expert Advisors → Allow algorithmic trading"}
        ti, ai = mt5.terminal_info(), mt5.account_info()
        out = {"package_installed": True, "initialized": True,
               "build": getattr(ti, "build", None), "path": getattr(ti, "path", None),
               "company": getattr(ti, "company", None),
               "connected_to_broker": bool(getattr(ti, "connected", False)),
               "algo_trading_allowed": bool(getattr(ti, "trade_allowed", False)),
               "community": bool(getattr(ti, "community_account", False)),
               "account": None if ai is None else {
                   "login": ai.login, "server": ai.server, "currency": ai.currency,
                   "balance": ai.balance, "equity": ai.equity, "leverage": ai.leverage,
                   "is_demo": ai.trade_mode == 0, "trade_allowed": getattr(ai, "trade_allowed", None)},
               "symbols_visible": len(mt5.symbols_get() or [])}
        mt5.shutdown()
        return out
    except Exception as e:
        return {"package_installed": True, "initialized": False, "reason": f"{type(e).__name__}: {e}"}


@router.get("/terminal")
def terminal(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Is there a usable MT5 terminal on this machine, and what does it say about itself?"""
    probe = _terminal_probe()
    system = platform.system()
    found = [p for p in WINDOWS_HINTS if os.path.exists(p)] if system == "Windows" else []
    accounts = db.query(BrokerAccount).filter(BrokerAccount.user_id == user.id,
                                             BrokerAccount.venue == "mt5").all()
    usable = bool(probe.get("package_installed") and probe.get("initialized"))
    return {
        "usable": usable,
        "platform": f"{system} {platform.release()}",
        "windows_only": True,
        "terminal_found_at": found,
        "terminal_on_path": shutil.which("terminal64.exe") if system == "Windows" else None,
        "accounts_configured": [{"id": a.id, "label": a.label, "login": a.login, "server": a.server,
                                 "symbols_checked": bool(a.symbols_checked) if hasattr(a, "symbols_checked") else None}
                                for a in accounts],
        "probe": probe,
        "next_step": ("link the account and press “Check my symbol names”"
                      if usable else
                      "run the executor on Windows (VPS or your PC), open MT5, log in, allow algorithmic "
                      "trading, then come back — the app cannot create a terminal for you"),
        "guide": "/mt5-brokers.html",
        "note": "nothing here places an order; it reports what the terminal says about itself",
    }
