"""Single-process trading engine service: lifecycle, persistence and event fan-out."""
from __future__ import annotations
import asyncio, json, logging, threading
from datetime import datetime, timezone
from typing import Any, Optional

from trading_engine.config import (BINANCE_INSTRUMENTS, DEFAULT_INSTRUMENTS, EngineConfig,
                                   InstrumentConfig, RiskConfig, TradingMode)
from trading_engine.engine import LIVE_CONFIRMATION_PHRASE, TradingEngine
from trading_engine.execution import MT5_AVAILABLE
from .broker_factory import build_broker, instruments_for

from .config import settings
from .database import SessionLocal
from .models import (AccountPerformance, BrokerAccount, ClosedPosition, OpenPosition, Order,
                     SystemLog, TradingHistory, TradingSignal)

log = logging.getLogger("bomeki.service")


class EngineService:
    def __init__(self):
        self._engine: Optional[TradingEngine] = None
        self._lock = threading.RLock()
        self._subscribers: set[asyncio.Queue] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self.last_snapshot: dict = {}
        self.active_account: dict | None = None

    # ------------------------------------------------------------------ setup
    def bind_loop(self, loop):
        self._loop = loop

    def build_config(self, mode: str | None = None, risk: dict | None = None,
                     instruments: list[dict] | None = None, strategies: list[str] | None = None,
                     session_filter: bool | None = None, source_binance: bool = False,
                     overrides: dict | None = None) -> EngineConfig:
        mode = (mode or settings.trading_mode).lower()
        risk = risk or {}
        overrides = overrides or {}
        cfg = EngineConfig(
            mode=TradingMode(mode),
            initial_capital=settings.initial_capital,
            scan_interval_sec=int(overrides.get("scan_interval_sec", settings.scan_interval_sec)),
            ai_filter_enabled=bool(overrides.get("ai_filter_enabled",
                                                 getattr(settings, "ai_filter_enabled", True))),
            min_signal_quality=float(overrides.get("min_signal_quality", 60.0)),
            session_filter_enabled=settings.session_filter_enabled if session_filter is None else session_filter,
            risk=RiskConfig(
                risk_per_trade_pct=float(risk.get("risk_per_trade_pct", settings.risk_per_trade_pct)),
                max_daily_loss_pct=float(risk.get("max_daily_loss_pct", settings.max_daily_loss_pct)),
                max_open_positions=int(risk.get("max_open_positions", settings.max_open_positions)),
                max_trades_per_day=int(risk.get("max_trades_per_day", settings.max_trades_per_day)),
                max_drawdown_pct=float(risk.get("max_drawdown_pct", settings.max_drawdown_pct)),
                min_risk_reward=float(risk.get("min_risk_reward", settings.min_risk_reward)),
            ),
            instruments=[InstrumentConfig(
                symbol=i["symbol"], asset_class=i.get("asset_class", "forex"), enabled=i.get("enabled", True),
                max_spread_points=i.get("max_spread_points", 30), timeframe=i.get("timeframe", "M15"),
                sessions=i.get("sessions") or ["london", "new_york"],
            ) for i in instruments] if instruments else
            [InstrumentConfig(c.symbol, c.asset_class, c.enabled, c.max_spread_points, c.atr_multiplier_sl,
                              c.atr_multiplier_tp, c.min_atr_pct, c.max_atr_pct, c.sessions, c.timeframe,
                              c.confirm_timeframes) for c in (BINANCE_INSTRUMENTS if source_binance else DEFAULT_INSTRUMENTS)],
            enabled_strategies=strategies or EngineConfig().enabled_strategies,
        )
        return cfg

    def resolve_account(self, account: "BrokerAccount | None" = None, account_id: int | None = None):
        """The selected account is the source of truth for which venue the engine trades."""
        if account is not None:
            return account
        with SessionLocal() as db:
            q = db.query(BrokerAccount)
            if account_id:
                q = q.filter(BrokerAccount.id == account_id)
            else:
                q = q.filter(BrokerAccount.is_selected == True)  # noqa: E712
            acct = q.order_by(BrokerAccount.id).first()
            if acct is None and not account_id:
                # first run: nothing configured yet -> create the labelled paper account
                acct = BrokerAccount(user_id=0, label="Paper simulator", venue="paper", broker="synthetic",
                                     testnet=True, is_selected=True)
                db.add(acct); db.commit(); db.refresh(acct)
            if acct is not None:
                db.expunge(acct)
            return acct

    def probe_account(self, acct) -> dict:
        """Real connectivity + permission check for the onboarding screen."""
        venue = acct.venue or "paper"
        if venue == "paper":
            return {"ok": True, "venue": "paper", "detail": "simulated venue needs no credentials",
                    "withdrawal_permission": False, "testnet": True}
        if venue == "mt5":
            if not MT5_AVAILABLE:
                return {"ok": False, "venue": "mt5",
                        "error": "MetaTrader5 package is not installed on this host (Windows-only). "
                                 "Deploy the execution service to a Windows VPS.",
                        "hint": "See documentation/BROKER_SETUP.md"}
            from .security import decrypt_secret
            b = MT5Broker(acct.terminal_path, acct.login, decrypt_secret(acct.credentials_enc), acct.server)
            try:
                if not b.connect():
                    return {"ok": False, "venue": "mt5", "error": "terminal login failed",
                            "hint": "check login/server/password and that the terminal is running with algo trading enabled"}
                a = b.account()
                return {"ok": True, "venue": "mt5", "equity": a.equity, "balance": a.balance,
                        "currency": a.currency, "server": a.server, "account_mode": a.mode,
                        "leverage": a.leverage, "withdrawal_permission": None}
            finally:
                b.shutdown()
        from .security import decrypt_secret
        from trading_engine.execution import BinanceBroker
        market = "futures" if venue.endswith("futures") else "spot"
        b = BinanceBroker(decrypt_secret(acct.api_key_enc), decrypt_secret(acct.credentials_enc),
                          market=market, testnet=bool(acct.testnet),
                          quote_asset=acct.quote_asset or "USDT", leverage=acct.leverage or 1)
        report = b.diagnose()
        report["note"] = ("paper trading on real Binance prices; add API credentials to place real orders"
                          if report.get("public_data_only") else report.get("note", ""))
        return report

    def start(self, mode: str | None = None, risk: dict | None = None, instruments=None,
              strategies=None, session_filter=None, live_phrase: str | None = None,
              account=None, account_id: int | None = None, overrides: dict | None = None) -> dict:
        with self._lock:
            if self._engine and self._engine.running:
                return {"ok": True, "already_running": True, "mode": self._engine.cfg.mode.value,
                        "broker": self._engine.broker.name}
            acct = self.resolve_account(account, account_id)
            venue = (acct.venue if acct else "paper") or "paper"
            cfg = self.build_config(mode, risk, instruments, strategies, session_filter,
                                    overrides=overrides,
                                    source_binance=venue.startswith("binance"))
            # never silently fall back to synthetic data unless explicitly permitted
            live_venue = venue != "paper"
            if not live_venue and not MT5_AVAILABLE and not settings.allow_synthetic_data:
                raise RuntimeError("synthetic venue disabled (ALLOW_SYNTHETIC_DATA=false) and no broker account selected")
            broker = build_broker(acct, cfg, cfg.mode)
            # MT5 brokers rename instruments (EURUSD.a, GOLD, WS30). Ask the terminal what it offers
            # and trade the names it actually has instead of failing every signal on a missing symbol.
            symbol_report = None
            if venue == "mt5":
                try:
                    from trading_engine.instruments.mapping import map_instruments
                    available = broker.symbols()
                    report = map_instruments([c.symbol for c in cfg.instruments], available)
                    for c in cfg.instruments:
                        if c.symbol in report["mapped"]:
                            c.symbol = report["mapped"][c.symbol]
                    symbol_report = {"mapped": report["mapped"], "unmapped": report["unmapped"],
                                     "ambiguous": report["ambiguous"]}
                    if report["unmapped"]:
                        self._log("warning", "service",
                                  f"{len(report['unmapped'])} instrument(s) are not offered by this "
                                  f"broker: {', '.join(report['unmapped'])}")
                except Exception as e:
                    symbol_report = {"error": f"symbol mapping skipped: {e}"}
            eng = TradingEngine(cfg, broker=broker, event_sink=self._on_event, notifier=self._notify)
            if cfg.mode is TradingMode.LIVE:
                if not live_phrase or not eng.authorize_live(live_phrase):
                    raise PermissionError("live trading requires the exact authorization phrase")
            if not eng.initialize():
                raise RuntimeError(f"engine failed to initialize: {eng.last_error}")
            self._engine = eng
            self.active_account = {"id": getattr(acct, "id", None), "venue": venue,
                                   "label": getattr(acct, "label", "Paper simulator"),
                                   "testnet": bool(getattr(acct, "testnet", True))}
            if cfg.mode is not TradingMode.BACKTEST:
                eng.start_background()
            self._log("info", "service",
                      f"engine started in {cfg.mode.value} mode on {eng.broker.name} "
                      f"(account: {self.active_account['label']})")
            return {"ok": True, "mode": cfg.mode.value, "broker": eng.broker.name,
                    "venue": venue, "account": self.active_account,
                    "live_data": venue != "paper",
                    "supports_short": getattr(eng.broker, "supports_short", True),
                    "instruments": [c.symbol for c in eng.instruments.enabled()],
                    "symbol_mapping": symbol_report}

    def stop(self) -> dict:
        with self._lock:
            if not self._engine: return {"ok": True, "running": False}
            self._engine.stop()
            self._log("warning", "service", "engine stopped by operator")
            return {"ok": True, "running": False}

    def restart(self, **kw) -> dict:
        self.stop()
        return self.start(**kw)

    @property
    def engine(self) -> TradingEngine:
        if self._engine is None:
            raise RuntimeError("engine not started")
        return self._engine

    def ensure_started(self):
        with self._lock:
            if self._engine is None and settings.auto_start_engine:
                try:
                    self.start()
                except Exception as e:
                    log.error("auto-start failed: %s", e)

    # ------------------------------------------------------------------ snapshot
    def snapshot(self) -> dict:
        with self._lock:
            if self._engine is None:
                self.ensure_started()
            if self._engine is None:
                return {"connected": False, "mode": settings.trading_mode, "error": "engine not started",
                        "account": {}, "markets": [], "positions": [], "signals": [], "orders": [],
                        "closed_trades": [], "equity_curve": [], "performance": {}, "risk": {},
                        "config": {}, "health": {}, "simulated": True}
            snap = self._engine.snapshot()
            snap["account_record"] = getattr(self, "active_account", None)
            self.last_snapshot = snap
            return snap

    # ------------------------------------------------------------------ events
    def _on_event(self, kind: str, payload: dict):
        try:
            self._persist(kind, payload)
        except Exception:
            log.exception("event persistence failed")
        try:
            self._broadcast({"type": kind, "payload": payload,
                             "ts": datetime.now(timezone.utc).isoformat()})
        except Exception:
            log.exception("broadcast failed")

    def _notify(self, level: str, message: str):
        self._log(level, "engine", message)

    def _log(self, level: str, source: str, message: str, context: dict | None = None):
        try:
            with SessionLocal() as db:
                db.add(SystemLog(level=level, source=source, message=message, context=context or {}))
                db.commit()
        except Exception:
            log.warning("could not persist log: %s", message)

    def _persist(self, kind: str, payload: dict):
        with SessionLocal() as db:
            if kind == "signal":
                db.add(TradingSignal(
                    symbol=payload.get("symbol", ""), side=payload.get("side", ""),
                    strategy=payload.get("strategy", ""), timeframe=payload.get("timeframe", ""),
                    entry=payload.get("entry", 0), stop_loss=payload.get("stop_loss", 0),
                    take_profit=payload.get("take_profit", 0), quality=payload.get("quality", 0),
                    risk_reward=payload.get("risk_reward", 0), status=payload.get("status", "accepted"),
                    rejection_reason=payload.get("rejection_reason", ""),
                    reasons=payload.get("reasons", []), confluence=payload.get("confluence", []),
                    conflicts=payload.get("conflicts", []), indicators=payload.get("indicators", {}),
                    volume=payload.get("volume", 0), risk_amount=payload.get("risk_amount", 0),
                    bar_time=str(payload.get("bar_time", "")),
                ))
            elif kind == "signal_update":
                sig = db.query(TradingSignal).filter(TradingSignal.id == payload.get("id")).first()
                if sig:
                    sig.status = payload.get("status", sig.status)
                    sig.rejection_reason = payload.get("rejection_reason", sig.rejection_reason)
                db.add(TradingHistory(kind="signal", symbol=payload.get("symbol", ""), payload=payload))
            elif kind == "order":
                db.add(Order(ticket=payload.get("ticket", 0), symbol=payload.get("symbol", ""),
                             side=payload.get("side", ""), volume=payload.get("volume", 0),
                             price=payload.get("price", 0), sl=payload.get("sl", 0), tp=payload.get("tp", 0),
                             strategy=payload.get("strategy", ""), ok=payload.get("ok", False),
                             retcode=payload.get("retcode", 0), message=payload.get("message", ""),
                             request=payload.get("request", {})))
            elif kind == "trade_closed":
                db.add(ClosedPosition(
                    ticket=payload.get("ticket", 0), symbol=payload.get("symbol", ""),
                    side=payload.get("side", ""), volume=payload.get("volume", 0),
                    entry_price=payload.get("entry", 0), exit_price=payload.get("exit", 0),
                    profit=payload.get("profit", 0), strategy=payload.get("strategy", ""),
                    reason=payload.get("reason", ""), r_multiple=payload.get("r_multiple", 0),
                ))
            elif kind in ("cycle", "engine_started", "emergency_stop", "suspension", "resumed", "live_authorized"):
                db.add(TradingHistory(kind="system" if kind != "cycle" else "risk", payload=payload))
                if kind == "cycle":
                    snap = self.last_snapshot.get("account") if self.last_snapshot else None
                    if snap:
                        db.add(AccountPerformance(
                            balance=snap.get("balance", 0), equity=snap.get("equity", 0),
                            free_margin=snap.get("free_margin", 0),
                            open_positions=len(self.last_snapshot.get("positions", [])),
                            trades_today=self.last_snapshot.get("risk", {}).get("trades_today", 0),
                            drawdown_pct=self.last_snapshot.get("risk", {}).get("drawdown_pct", 0),
                        ))
            db.commit()

    # ------------------------------------------------------------------ websocket fan-out
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q):
        self._subscribers.discard(q)

    def _broadcast(self, message: dict):
        if not self._loop or not self._subscribers: return
        for q in list(self._subscribers):
            try:
                self._loop.call_soon_threadsafe(q.put_nowait, message)
            except Exception:
                self._subscribers.discard(q)


service = EngineService()


def sync_positions_table(snapshot: dict):
    """Mirror the broker's authoritative open positions into PostgreSQL."""
    try:
        with SessionLocal() as db:
            db.query(OpenPosition).delete()
            for p in snapshot.get("positions", []):
                db.add(OpenPosition(
                    ticket=p.get("ticket", 0), symbol=p.get("symbol", ""), side=p.get("side", ""),
                    volume=p.get("volume", 0), entry_price=p.get("entry_price", 0),
                    stop_loss=p.get("stop_loss", 0), take_profit=p.get("take_profit", 0),
                    current_price=p.get("current_price", 0), profit=p.get("profit", 0),
                    strategy=p.get("strategy", ""),
                ))
            db.commit()
    except Exception:
        log.exception("position sync failed")
