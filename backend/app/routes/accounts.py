"""Broker account onboarding: add, test, activate, delete.

Credentials are encrypted with Fernet before they touch the database and are never
returned by any endpoint. `test` performs a real authenticated call against the venue.
"""
from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..broker_factory import VENUES, instruments_for
from ..database import get_db
from ..deps import get_current_user, rate_limit
from ..engine_service import service
from ..models import AuditLog, BrokerAccount, User
from ..security import encrypt_secret
from trading_engine.config import EngineConfig, TradingMode
from trading_engine.execution import BinanceBroker, MT5_AVAILABLE, MT5Broker

router = APIRouter(prefix="/api/accounts", tags=["accounts"],
                   dependencies=[Depends(rate_limit), Depends(get_current_user)])


class AccountIn(BaseModel):
    venue: str = Field(description="paper | mt5 | binance_spot | binance_futures")
    label: str = ""
    # binance
    api_key: str = ""
    api_secret: str = ""
    testnet: bool = True
    leverage: int = 1
    quote_asset: str = "USDT"
    # mt5
    login: int = 0
    password: str = ""
    server: str = ""
    terminal_path: str = ""


class KeyCheckIn(BaseModel):
    """Keys to verify *before* anything is written to the database."""
    venue: str = Field(default="binance_spot", description="binance_spot | binance_futures")
    api_key: str = Field(min_length=10, description="the API key from Binance")
    api_secret: str = Field(min_length=10, description="the secret shown once at creation")
    testnet: bool = False
    quote_asset: str = "USDT"
    leverage: int = 1


def _public(a: BrokerAccount) -> dict:
    return {
        "id": a.id, "label": a.label, "venue": a.venue, "broker": a.broker, "server": a.server,
        "login": a.login, "testnet": a.testnet, "leverage": a.leverage, "quote_asset": a.quote_asset,
        "is_selected": a.is_selected, "account_type": a.account_type,
        "credential_hint": ("••••" + a.login.__str__()[-4:]) if a.venue == "mt5" and a.login else
                           ("api key stored" if a.api_key_enc else
                            ("public data only (paper)" if a.venue.startswith("binance") else "no credentials")),
        "venue_note": VENUES.get(a.venue, {}).get("note", ""),
        "short_selling": VENUES.get(a.venue, {}).get("short", True),
    }


@router.get("/venues")
def venues():
    return VENUES


@router.get("")
def list_accounts(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(BrokerAccount).filter(BrokerAccount.user_id == user.id).order_by(BrokerAccount.id).all()
    out = [_public(a) for a in rows]
    if not out:
        # surface the built-in paper account the engine is already running on
        sys_acct = db.query(BrokerAccount).filter(BrokerAccount.user_id == 0,
                                                 BrokerAccount.is_selected == True).first()  # noqa: E712
        if sys_acct is not None:
            item = _public(sys_acct)
            item["system_default"] = True
            item["label"] = "Paper simulator (built-in)"
            out.append(item)
    return out


@router.post("/check-keys")
def check_keys(body: KeyCheckIn):
    """Test Binance keys without saving them.

    The onboarding flow is paste → **test** → save, so a typo or the wrong permission is caught before
    a broken account exists. This performs real signed requests (ping, exchange info, account read);
    it never places an order and never stores the key.
    """
    if not body.venue.startswith("binance"):
        raise HTTPException(status_code=422, detail="this check is for Binance keys only")
    market = "futures" if body.venue.endswith("futures") else "spot"
    broker = BinanceBroker(body.api_key.strip(), body.api_secret.strip(), market=market,
                           testnet=bool(body.testnet), quote_asset=body.quote_asset or "USDT",
                           leverage=body.leverage or 1)
    report = broker.diagnose()
    report["next_step"] = ("Save it — then set risk per trade before switching to live."
                           if report.get("ok") and not report.get("public_data_only")
                           else report.get("hint") or "Fix the item above, then test again.")
    if report.get("withdrawal_permission") is True:
        report["next_step"] = ("This key can WITHDRAW funds. Turn withdrawals off in Binance → API "
                               "Management before using it. The bot never needs that permission.")
        report["warning"] = "withdrawals enabled"
    return report


@router.post("")
def add_account(body: AccountIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.venue not in VENUES:
        raise HTTPException(status_code=400, detail=f"unknown venue {body.venue}")
    if body.venue in ("binance_spot", "binance_futures") and bool(body.api_key) != bool(body.api_secret):
        raise HTTPException(status_code=400, detail="provide BOTH api_key and api_secret (or neither for data-only paper mode)")
    if body.venue == "mt5" and not (body.login and body.server):
        raise HTTPException(status_code=400, detail="login and server are required for MetaTrader 5")
    acct = BrokerAccount(
        user_id=user.id, label=body.label or VENUES[body.venue]["label"], venue=body.venue,
        broker=body.venue, server=body.server, login=body.login,
        credentials_enc=encrypt_secret(body.api_secret or body.password),
        api_key_enc=encrypt_secret(body.api_key),
        testnet=body.testnet, leverage=max(1, body.leverage), quote_asset=body.quote_asset or "USDT",
        account_type=("data_only" if body.venue.startswith("binance") and not body.api_key
                      else ("demo" if body.testnet else "real")),
        terminal_path=body.terminal_path,
    )
    db.add(acct)
    db.add(AuditLog(user_id=user.id, action="account_added",
                    detail={"venue": body.venue, "label": acct.label, "testnet": body.testnet}))
    db.commit()
    db.refresh(acct)
    return _public(acct)


class AccountPatch(BaseModel):
    """Everything a user may change after linking without re-entering the whole account."""
    label: str | None = None
    testnet: bool | None = None
    leverage: int | None = None
    quote_asset: str | None = None
    api_key: str | None = None
    api_secret: str | None = None
    password: str | None = None
    server: str | None = None
    login: int | None = None
    terminal_path: str | None = None


@router.patch("/{account_id}")
def update_account(account_id: int, body: AccountPatch, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    acct = db.query(BrokerAccount).filter(BrokerAccount.id == account_id,
                                          BrokerAccount.user_id == user.id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="account not found")
    changed = []
    for field in ("label", "testnet", "quote_asset", "server", "terminal_path"):
        val = getattr(body, field)
        if val is not None:
            setattr(acct, field, val); changed.append(field)
    if body.leverage is not None:
        acct.leverage = max(1, body.leverage); changed.append("leverage")
    if body.login is not None:
        acct.login = body.login; changed.append("login")
    if body.api_key is not None:
        acct.api_key_enc = encrypt_secret(body.api_key); changed.append("api_key")
    secret = body.api_secret if body.api_secret is not None else body.password
    if secret is not None:
        acct.credentials_enc = encrypt_secret(secret); changed.append("secret")
    if acct.venue.startswith("binance"):
        acct.account_type = "data_only" if not acct.api_key_enc else ("demo" if acct.testnet else "real")
    db.add(AuditLog(user_id=user.id, action="account_updated",
                    detail={"account_id": acct.id, "fields": changed}))
    db.commit()
    db.refresh(acct)
    return _public(acct)


@router.post("/{account_id}/test")
def test_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = db.query(BrokerAccount).filter(BrokerAccount.id == account_id,
                                          BrokerAccount.user_id == user.id).first()
    if not acct: raise HTTPException(status_code=404, detail="account not found")
    report = service.probe_account(acct)
    db.add(AuditLog(user_id=user.id, action="account_tested", detail={"account_id": acct.id, "ok": report.get("ok")}))
    db.commit()
    return report


@router.post("/{account_id}/select")
def select_account(account_id: int, restart: bool = False, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    acct = db.query(BrokerAccount).filter(BrokerAccount.id == account_id,
                                          BrokerAccount.user_id == user.id).first()
    if not acct: raise HTTPException(status_code=404, detail="account not found")
    db.query(BrokerAccount).filter(BrokerAccount.user_id == user.id).update({"is_selected": False})
    acct.is_selected = True
    db.add(AuditLog(user_id=user.id, action="account_selected", detail={"account_id": acct.id,
                                                                      "venue": acct.venue}))
    db.commit()
    result = {"ok": True, "selected": _public(acct)}
    if restart:
        try:
            service.stop()
            result["engine"] = service.start(account=acct)
        except Exception as e:
            result["engine_error"] = str(e)
    return result


@router.delete("/{account_id}")
def delete_account(account_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    acct = db.query(BrokerAccount).filter(BrokerAccount.id == account_id,
                                          BrokerAccount.user_id == user.id).first()
    if not acct: raise HTTPException(status_code=404, detail="account not found")
    if acct.is_selected:
        raise HTTPException(status_code=409, detail="cannot delete the active account; select another first")
    db.delete(acct)
    db.add(AuditLog(user_id=user.id, action="account_deleted", detail={"account_id": account_id}))
    db.commit()
    return {"ok": True}


class SymbolMapIn(BaseModel):
    symbols: list[str] = Field(default_factory=list,
                               description="instruments you want to trade; empty = the engine's own watchlist")


@router.post("/{account_id}/symbol-map")
def symbol_map(account_id: int, body: SymbolMapIn | None = None,
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Which of your broker's symbols correspond to the instruments this engine trades.

    Brokers rename things — `EURUSD.a`, `GOLD`, `WS30`, `USTEC`. This asks the terminal what it
    actually offers and matches it, rather than shipping a "supported brokers" list that would be
    fiction. Ambiguity is reported, never guessed.
    """
    from datetime import datetime, timezone
    from ..security import decrypt_secret
    from trading_engine.instruments.mapping import map_instruments

    acct = db.query(BrokerAccount).filter(BrokerAccount.id == account_id,
                                          BrokerAccount.user_id == user.id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="account not found")
    if acct.venue != "mt5":
        raise HTTPException(status_code=409, detail=(
            f"symbol mapping is a MetaTrader 5 concern; this account is on {acct.venue}. "
            "Binance and paper use canonical names, so there is nothing to map."))
    if not MT5_AVAILABLE:
        raise HTTPException(status_code=409, detail=(
            "the MetaTrader5 package is not installed on this host (it is Windows-only), so the "
            "terminal cannot be asked which symbols it offers. Run the executor on a Windows machine "
            "or VPS — see documentation/BROKER_SETUP.md."))
    broker = MT5Broker(acct.terminal_path, acct.login, decrypt_secret(acct.credentials_enc), acct.server)
    try:
        if not broker.connect():
            raise HTTPException(status_code=409, detail="the terminal refused the login; check login/server/password")
        available = broker.symbols()
        wanted = [s.strip().upper() for s in (body.symbols if body else []) if s.strip()]
        if not wanted:
            from trading_engine.config import DEFAULT_INSTRUMENTS
            wanted = [c.symbol for c in DEFAULT_INSTRUMENTS]
        report = map_instruments(wanted, available)
        details = []
        for expected, resolved in report["mapped"].items():
            info = broker.symbol_info(resolved)
            details.append({"expected": expected, "broker_symbol": resolved,
                            "digits": getattr(info, "digits", None),
                            "spread_points": getattr(info, "spread_points", None),
                            "volume_min": getattr(info, "volume_min", None),
                            "volume_step": getattr(info, "volume_step", None)})
        db.add(AuditLog(user_id=user.id, action="symbol_map_checked",
                        detail={"account_id": acct.id, "mapped": len(report["mapped"]),
                                "unmapped": report["unmapped"]}))
        db.commit()
        return {"ok": True, "as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "broker_symbols_offered": len(available), **report, "symbol_info": details}
    finally:
        try:
            broker.shutdown()
        except Exception:
            pass
