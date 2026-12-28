"""Every setting that matters, in one registry.

The settings screen is generated from `REGISTRY` below, so a new knob is one dictionary entry and it
appears — with its range, its default, its help text and whether it needs an engine restart — in the UI
and in the API. That is the point: no control can exist in the interface without a validated, persisted
value behind it, and no value can change without being written to the audit log.

Where a value comes from, in order: what you saved (`app_settings`) → what the running engine is actually
using → the application default. `source` is returned per field so the screen can say *why* a number is
what it is.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, rate_limit
from ..engine_service import service
from ..models import AppSetting, AuditLog, RiskConfig, User

router = APIRouter(prefix="/api/settings", tags=["settings"],
                   dependencies=[Depends(rate_limit), Depends(get_current_user)])

STRATEGIES = ["scalping", "trend_following", "ma_crossover", "rsi_reversal", "macd_confirmation",
              "breakout", "multi_timeframe"]


def F(key, label, group, kind, default, help_text="", lo=None, hi=None, step=None,
      restart=True, unit="", options=None):
    return {"key": key, "label": label, "group": group, "kind": kind, "default": default,
            "help": help_text, "min": lo, "max": hi, "step": step, "restart": restart,
            "unit": unit, "options": options}


REGISTRY: list[dict] = [
    # ───────────────────────── risk ─────────────────────────
    F("risk_per_trade_pct", "Risk per trade", "risk", "number", 0.25,
      "The most a single trade can lose, as a share of equity. The position size is derived from this "
      "and the stop distance — it is never guessed.", 0.01, 5.0, 0.01, unit="%"),
    F("max_daily_loss_pct", "Daily loss limit", "risk", "number", 1.0,
      "When the day's loss reaches this, new entries stop until tomorrow. Open trades keep their stops.",
      0.1, 20.0, 0.1, unit="%"),
    F("max_drawdown_pct", "Max drawdown", "risk", "number", 5.0,
      "Peak-to-trough. At this level the engine halts instead of trying to trade its way back.",
      1.0, 50.0, 0.5, unit="%"),
    F("max_open_positions", "Max open positions", "risk", "number", 1,
      "How many trades can be open at once. One position at a time is the default because correlated "
      "positions are one bet wearing several hats.", 1, 20, 1),
    F("max_trades_per_day", "Max trades per day", "risk", "number", 3,
      "A hard stop on overtrading. The engine reports how many are used on the home screen.",
      1, 50, 1),
    F("min_risk_reward", "Minimum reward : risk", "risk", "number", 2.0,
      "A setup must offer at least this multiple of its risk or it is skipped.", 0.5, 10.0, 0.1),

    # ───────────────────────── engine ─────────────────────────
    F("scan_interval_sec", "Scan interval", "engine", "number", 15,
      "How often the bot looks for trades. Shorter is not better: each look costs data and makes "
      "overtrading easier.", 5, 3600, 5, unit="s"),
    F("ai_filter_enabled", "AI quality filter", "engine", "bool", True,
      "Scores each signal before it can become a trade. Measured at −0.18R per trade on the test set — "
      "keep it on only if your own results say it helps."),
    F("min_signal_quality", "Minimum quality score", "engine", "number", 60,
      "Signals below this score are rejected even when the AI filter is on. Lower it to see more trades, "
      "not better ones.", 0, 100, 1),
    F("session_filter_enabled", "Only trade in session", "engine", "bool", True,
      "Skip instruments outside their configured trading sessions (e.g. no EURUSD at 03:00)."),

    # ───────────────────── protection (applies live) ─────────────────────
    F("news_before_min", "News blackout — before", "protection", "number", 30,
      "Minutes before a high-impact event when new entries are paused.", 0, 240, 5, restart=False,
      unit="min"),
    F("news_after_min", "News blackout — after", "protection", "number", 30,
      "Minutes after the event. Open trades are never closed by this — only new entries pause.",
      0, 240, 5, restart=False, unit="min"),
    F("news_medium_too", "Also block medium-impact events", "protection", "bool", False,
      "Off by default: blocking every medium event silences the bot for most of the week.",
      restart=False),

    # ───────────────────────── what is traded ─────────────────────────
    F("enabled_strategies", "Strategies", "trading", "multi", STRATEGIES,
      "Only these strategies may produce signals."),
    F("enabled_instruments", "Instruments", "trading", "multi", [],
      "Only these instruments are scanned. Anything your broker does not offer will show as unmapped."),
]

BY_KEY = {f["key"]: f for f in REGISTRY}
GROUPS = [
    {"id": "risk", "title": "Risk limits", "apply": "restart",
     "blurb": "The part of the system that decides whether you survive a bad week. Every value here is enforced."},
    {"id": "engine", "title": "How the bot looks for trades", "apply": "restart",
     "blurb": "Speed and selectivity. Restarting the engine applies these."},
    {"id": "protection", "title": "Event protection", "apply": "live",
     "blurb": "Applies immediately, without a restart."},
    {"id": "trading", "title": "What is traded", "apply": "restart",
     "blurb": "Strategies and instruments. Restarting the engine applies these."},
]


class SettingsPatch(BaseModel):
    values: dict = Field(default_factory=dict)
    apply: bool = Field(default=False, description="restart the engine now so the values take effect")


# ───────────────────────── reading ─────────────────────────
def _stored(db: Session, user_id: int) -> dict:
    rows = db.query(AppSetting).filter(AppSetting.user_id == user_id).all()
    return {r.key: r.value for r in rows}


def _risk_row(db: Session, user_id: int) -> RiskConfig | None:
    return db.query(RiskConfig).filter(RiskConfig.user_id == user_id, RiskConfig.active == True).first()  # noqa: E712


def _current(db: Session, user: User) -> tuple[dict, dict]:
    """Return (values, sources) — every field resolved with the reason it has that value."""
    stored = _stored(db, user.id)
    engine = service._engine
    cfg = getattr(engine, "cfg", None)
    risk_row = _risk_row(db, user.id)
    live_risk = getattr(cfg, "risk", None)

    values: dict = {}
    sources: dict = {}
    for f in REGISTRY:
        k = f["key"]
        if k in stored and stored[k] is not None:
            values[k], sources[k] = stored[k], "saved"
        elif k in ("risk_per_trade_pct", "max_daily_loss_pct", "max_open_positions", "max_trades_per_day",
                   "max_drawdown_pct", "min_risk_reward"):
            live_val = getattr(live_risk, k, None) if live_risk is not None else None
            row_val = getattr(risk_row, k, None) if risk_row is not None else None
            values[k] = live_val if live_val is not None else (row_val if row_val is not None else f["default"])
            sources[k] = "engine" if live_val is not None else ("database" if row_val is not None else "default")
        elif k in ("scan_interval_sec", "ai_filter_enabled", "min_signal_quality", "session_filter_enabled"):
            live_val = getattr(cfg, k, None) if cfg is not None else None
            values[k] = live_val if live_val is not None else f["default"]
            sources[k] = "engine" if live_val is not None else "default"
        elif k == "enabled_strategies":
            live_val = list(getattr(cfg, "enabled_strategies", []) or [])
            values[k] = live_val or list(f["default"])
            sources[k] = "engine" if live_val else "default"
        elif k == "enabled_instruments":
            insts = getattr(cfg, "instruments", None)
            if insts:
                values[k] = [i.symbol for i in insts if getattr(i, "enabled", True)]
                sources[k] = "engine"
            else:
                values[k] = list(f["default"])
                sources[k] = "default"
        else:
            values[k] = f["default"]
            sources[k] = "default"
    return values, sources


def _instrument_options() -> list[dict]:
    engine = service._engine
    insts = getattr(getattr(engine, "cfg", None), "instruments", None)
    if insts:
        return [{"value": i.symbol, "label": f"{i.symbol} · {getattr(i, 'asset_class', '')} · {getattr(i, 'timeframe', '')}"}
                for i in insts]
    from trading_engine.config import DEFAULT_INSTRUMENTS
    return [{"value": c.symbol, "label": f"{c.symbol} · {c.asset_class} · {c.timeframe}"} for c in DEFAULT_INSTRUMENTS]


@router.get("")
def read_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything the settings screen needs: the schema, the current values and where each came from."""
    values, sources = _current(db, user)
    fields = []
    for f in REGISTRY:
        item = dict(f)
        item["value"] = values.get(f["key"])
        item["source"] = sources.get(f["key"], "default")
        if f["key"] == "enabled_strategies":
            item["options"] = [{"value": s, "label": s.replace("_", " ")} for s in STRATEGIES]
        if f["key"] == "enabled_instruments":
            item["options"] = _instrument_options()
        fields.append(item)
    guard = None
    try:
        from .news import _guard
        g = _guard()
        st = g.status()
        guard = {"before_min": int(g.before.total_seconds() // 60),
                 "after_min": int(g.after.total_seconds() // 60),
                 "impacts": list(g.block_impacts),
                 "configured": bool(st.get("configured")),
                 "events_loaded": st.get("events_loaded", 0)}
    except Exception:
        guard = None
    return {
        "groups": GROUPS, "fields": fields, "values": values, "sources": sources,
        "engine_running": bool(getattr(service._engine, "running", False)),
        "mode": getattr(getattr(service._engine, "cfg", None), "mode", None).value
                if getattr(service._engine, "cfg", None) is not None else None,
        "news_guard": guard,
        "job": _job_snapshot(),
        "note": ("nothing here places an order; changes are validated, saved, written to the audit log, "
                 "and applied either immediately or on the next engine start"),
    }


# ─────────────────────── restarting the engine ───────────────────────
# Rebuilding the engine means reconnecting the broker and re-reading its instrument list, which on a
# real venue can take half a minute. A button that freezes for thirty seconds looks broken, and a button
# that returns "applied" before the engine is up would be a lie. So the restart runs in one background
# thread and reports itself here: `state` is running / done / failed, and the screen polls until it can
# say what actually happened.
_JOB_LOCK = threading.Lock()
_JOB: dict = {"state": "idle", "label": "", "message": "", "started_at": None, "finished_at": None}


def _job_snapshot() -> dict:
    with _JOB_LOCK:
        snap = dict(_JOB)
    if snap["started_at"]:
        end = snap["finished_at"] or time.time()
        snap["seconds"] = round(end - snap["started_at"], 1)
    else:
        snap["seconds"] = 0.0
    return snap


def _apply_in_background(label: str, **kw) -> tuple[bool, str]:
    """Kick off `service.restart(...)` in a thread. Returns (started, why-not)."""
    with _JOB_LOCK:
        if _JOB["state"] == "running":
            return False, f"a restart is already in progress ({_JOB['label']})"
        _JOB.update(state="running", label=label, message=f"restarting: {label}",
                    started_at=time.time(), finished_at=None)

    def run():
        try:
            res = service.restart(**kw)
            msg = (f"engine restarted in {res.get('mode', '?')} mode on {res.get('broker', '?')} "
                   f"and is running with these values")
            state = "done"
        except Exception as e:                                   # never report success we did not get
            msg, state = f"the engine restart failed: {e} — the values are saved and apply next time it starts", "failed"
        with _JOB_LOCK:
            _JOB.update(state=state, message=msg, finished_at=time.time())

    threading.Thread(target=run, name="settings-restart", daemon=True).start()
    return True, ""


# ───────────────────────── writing ─────────────────────────
def _validate(values: dict) -> dict:
    clean: dict = {}
    errors: dict = {}
    for k, v in values.items():
        f = BY_KEY.get(k)
        if not f:
            errors[k] = "unknown setting"
            continue
        kind = f["kind"]
        try:
            if kind == "number":
                n = float(v)
                if not (f["min"] <= n <= f["max"]):
                    errors[k] = f"must be between {f['min']} and {f['max']}"
                    continue
                clean[k] = int(n) if float(n).is_integer() and f["step"] == 1 else n
            elif kind == "bool":
                clean[k] = bool(v)
            elif kind == "multi":
                if not isinstance(v, list):
                    errors[k] = "must be a list"
                    continue
                clean[k] = [str(x) for x in v]
            else:
                clean[k] = v
        except (TypeError, ValueError):
            errors[k] = "not a number"
    if errors:
        raise HTTPException(status_code=422, detail={"message": "some values were rejected", "fields": errors})
    return clean


@router.put("")
def write_settings(body: SettingsPatch, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Validate → persist → (optionally) apply. Never applies a rejected value, never silently ignores one."""
    clean = _validate(body.values)

    for k, v in clean.items():
        row = db.query(AppSetting).filter(AppSetting.user_id == user.id, AppSetting.key == k).first()
        if row:
            row.value = v
        else:
            db.add(AppSetting(user_id=user.id, key=k, value=v))

    # risk values live in risk_configs as well — that is what the engine reads on start
    risk_keys = {"risk_per_trade_pct", "max_daily_loss_pct", "max_open_positions",
                 "max_trades_per_day", "max_drawdown_pct", "min_risk_reward"}
    risk_updates = {k: v for k, v in clean.items() if k in risk_keys}
    if risk_updates:
        cfg = _risk_row(db, user.id)
        if not cfg:
            cfg = RiskConfig(user_id=user.id)
            db.add(cfg)
        for k, v in risk_updates.items():
            setattr(cfg, k, v)

    # event protection is a live knob on the running guard
    applied_live = []
    if {"news_before_min", "news_after_min", "news_medium_too"} & set(clean):
        try:
            from .news import _guard
            g = _guard()
            if "news_before_min" in clean:
                g.before = timedelta(minutes=int(clean["news_before_min"]))
            if "news_after_min" in clean:
                g.after = timedelta(minutes=int(clean["news_after_min"]))
            if "news_medium_too" in clean:
                g.block_impacts = ("high", "medium") if clean["news_medium_too"] else ("high",)
            applied_live.append("event protection")
        except Exception as e:                       # never claim a live apply that did not happen
            applied_live.append(f"event protection NOT applied: {e}")

    db.add(AuditLog(user_id=user.id, action="settings_changed",
                    detail={"keys": sorted(clean), "apply": body.apply}))
    db.commit()

    applied, applying, note = False, False, "saved — takes effect the next time you start the engine"
    engine = service._engine
    if body.apply and getattr(engine, "running", False):
        values, _ = _current(db, user)
        started, why_not = _apply_in_background(
            "settings applied",
            mode=getattr(engine.cfg, "mode").value if getattr(engine.cfg, "mode", None) else None,
            risk={k: values[k] for k in risk_keys},
            strategies=values.get("enabled_strategies"),
            instruments=[{"symbol": s, "enabled": True} for s in values.get("enabled_instruments", [])] or None,
            session_filter=bool(values.get("session_filter_enabled", True)),
            overrides={"scan_interval_sec": values.get("scan_interval_sec"),
                       "ai_filter_enabled": values.get("ai_filter_enabled"),
                       "min_signal_quality": values.get("min_signal_quality")},
        )
        if started:
            applying = True
            note = ("saved and the engine is restarting with them now — it reconnects to the broker, "
                    "which can take up to about half a minute")
        else:
            note = f"saved; {why_not}, so they apply when that restart finishes"
    elif body.apply and not getattr(engine, "running", False):
        note = "saved — the engine is stopped, so these apply when you start it"

    values, sources = _current(db, user)
    return {"ok": True, "changed": sorted(clean), "applied": applied, "applying": applying,
            "applied_live": applied_live, "note": note, "values": values, "sources": sources,
            "job": _job_snapshot()}


@router.post("/reset")
def reset_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Back to the defaults in this file — and actually back: the risk row is reset and, if the engine is
    running, it is restarted with them, so the values you read afterwards are the ones in force."""
    db.query(AppSetting).filter(AppSetting.user_id == user.id).delete()
    defaults = {f["key"]: f["default"] for f in REGISTRY}

    risk_keys = {"risk_per_trade_pct", "max_daily_loss_pct", "max_open_positions",
                 "max_trades_per_day", "max_drawdown_pct", "min_risk_reward"}
    cfg = _risk_row(db, user.id)
    if not cfg:
        cfg = RiskConfig(user_id=user.id)
        db.add(cfg)
    for k in risk_keys:
        setattr(cfg, k, defaults[k])

    try:
        from .news import _guard
        g = _guard()
        g.before = timedelta(minutes=int(defaults["news_before_min"]))
        g.after = timedelta(minutes=int(defaults["news_after_min"]))
        g.block_impacts = ("high", "medium") if defaults["news_medium_too"] else ("high",)
    except Exception:
        pass                                    # no running engine = nothing live to reset

    engine = service._engine
    applying = False
    if getattr(engine, "running", False):
        applying, _why = _apply_in_background(
            "defaults restored",
            mode=getattr(getattr(engine, "cfg", None), "mode").value,
            risk={k: defaults[k] for k in risk_keys},
            strategies=defaults["enabled_strategies"], instruments=None,
            session_filter=bool(defaults["session_filter_enabled"]),
            overrides={"scan_interval_sec": defaults["scan_interval_sec"],
                       "ai_filter_enabled": defaults["ai_filter_enabled"],
                       "min_signal_quality": defaults["min_signal_quality"]})
    db.add(AuditLog(user_id=user.id, action="settings_reset",
                    detail={"engine_restarting": applying}))
    db.commit()
    # After a reset every field really is at its registry default — say that, rather than reading the
    # engine, which for the second or two until the restart lands is still using the old numbers.
    values = {f["key"]: f["default"] for f in REGISTRY}
    sources = {f["key"]: "default" for f in REGISTRY}
    note = ("defaults restored, and the engine is restarting with them now"
            if applying else "defaults restored; they apply the next time you start the engine")
    return {"ok": True, "note": note, "applying": applying, "job": _job_snapshot(),
            "values": values, "sources": sources}
