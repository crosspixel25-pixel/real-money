"""TradingEngine - orchestrates scan -> analyse -> risk -> execute -> manage.

Pipeline is deliberately serial and conservative:

    scan -> strategies -> AI filter (may only reject/downgrade) -> RiskManager (final authority)
         -> execute -> broker confirmation -> position management -> reconciliation

Nothing here fabricates prices or fills: prices come from the broker adapter and every order
result comes from the broker's own execution response.
"""
from __future__ import annotations

import uuid
import logging, threading, time, traceback
from collections import deque
from datetime import datetime, timezone
from typing import Callable, Optional
import pandas as pd

from .analytics import stats_from_trades
from .ai_analysis import AIAnalyzer
from .config import DEFAULT_INSTRUMENTS, EngineConfig, InstrumentConfig, TradingMode
from .execution import (BaseBroker, BrokerUnavailable, MT5Broker, MT5_AVAILABLE, OfflineFeed,
                        PaperBroker, BinanceBroker)
from .instruments import InstrumentManager
from .market_scanner import MarketScanner
from .models import Position, RiskDecision, Side, Signal, SignalStatus, SymbolInfo
from .monitoring import HealthMonitor
from .position_manager import PositionManager, TrailConfig
from .news_guard import NewsGuard
from .risk_management import RiskManager
from .sessions import current_session, is_market_open, session_open
from .strategies import build_strategies
from .technical_analysis import prepare, snapshot_at

log = logging.getLogger("bomeki.engine")

LIVE_CONFIRMATION_PHRASE = "I UNDERSTAND THE RISK AND AUTHORIZE LIVE TRADING"


class TradingEngine:
    def __init__(self, cfg: EngineConfig, broker: BaseBroker | None = None,
                 event_sink: Callable[[str, dict], None] | None = None,
                 notifier: Callable[[str, str], None] | None = None):
        self.cfg = cfg
        self.magic = 20260101
        self.event_sink = event_sink or (lambda kind, payload: None)
        self.notifier = notifier or (lambda level, msg: log.warning("[%s] %s", level, msg))
        self.broker: BaseBroker = broker or self._build_broker()
        self.instruments = InstrumentManager(cfg.instruments or DEFAULT_INSTRUMENTS)
        self.strategies = build_strategies(cfg.enabled_strategies)
        self.risk = RiskManager(cfg.risk, info_provider=self._info)
        self.ai = AIAnalyzer(min_quality=cfg.min_signal_quality)
        self.scanner = MarketScanner(self.broker, self.instruments, cfg.session_filter_enabled)
        self.positions = PositionManager(self.broker, TrailConfig())
        self.health = HealthMonitor(self)
        self.scan_rows: list[dict] = []
        self.signals: deque = deque(maxlen=300)
        self.orders: deque = deque(maxlen=300)
        self.closed_trades: list[dict] = []
        self.equity_curve: list[dict] = [{"t": datetime.now(timezone.utc).isoformat(), "equity": cfg.initial_capital}]
        self.open_tickets: set[int] = set()
        self.live_authorized = False
        self.auth_phrase = ""
        self.auto_restart_guard = True
        self._closed_cursor = 0
        self._last_trade_key: dict[str, str] = {}
        self._recent_signal_keys: deque = deque(maxlen=64)
        # propose-then-confirm: a trade is shown to a human before it is placed
        self._proposals: dict[str, dict] = {}
        self._proposal_lock = threading.Lock()
        self.proposal_ttl_sec = 180
        # scheduled-event blackout: refuses new entries around declared high-impact events.
        # Exits are never blocked. With no events file it reports "not configured" honestly.
        self.news = NewsGuard(getattr(cfg, "events_path", None) or "config/events.json")
        self.max_entry_drift = 0.25
        # while a human is reviewing a proposal, the autonomous loop stops opening new trades so the
        # person does not lose the opportunity to their own bot. Exits and protection keep running.
        self._user_review_until = 0.0
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.running = False
        self.last_error = ""
        self.started_at = None
        self.cycle_count = 0
        self._last_equity_point = 0.0

    # ------------------------------------------------------------------ setup
    def _build_broker(self) -> BaseBroker:
        mode = self.cfg.mode
        if self.cfg.venue in ("binance_spot", "binance_futures") and self.cfg.binance_api_key:
            market = "futures" if self.cfg.venue.endswith("futures") else "spot"
            bn = BinanceBroker(self.cfg.binance_api_key, self.cfg.binance_api_secret, market=market,
                               testnet=self.cfg.binance_testnet, quote_asset=self.cfg.binance_quote,
                               leverage=self.cfg.binance_leverage, magic=self.magic)
            if mode is TradingMode.PAPER:
                return PaperBroker(bn, balance=self.cfg.initial_capital,
                                   slippage_points=self.cfg.slippage_points,
                                   commission_per_lot=self.cfg.commission_per_lot)
            return bn
        if mode is TradingMode.LIVE or (mode is TradingMode.PAPER and MT5_AVAILABLE and self.cfg.mt5_login):
            mt5b = MT5Broker(self.cfg.mt5_path, self.cfg.mt5_login, self.cfg.mt5_password,
                             self.cfg.mt5_server, self.magic)
            if mode is TradingMode.PAPER:
                return PaperBroker(mt5b, balance=self.cfg.initial_capital,
                                   slippage_points=self.cfg.slippage_points,
                                   commission_per_lot=self.cfg.commission_per_lot)
            return mt5b
        # paper mode without MT5 on this host -> offline synthetic feed (clearly labelled)
        feed = OfflineFeed(balance=self.cfg.initial_capital,
                           symbols=[c.symbol for c in (self.cfg.instruments or DEFAULT_INSTRUMENTS)])
        return PaperBroker(feed, balance=self.cfg.initial_capital,
                           slippage_points=self.cfg.slippage_points,
                           commission_per_lot=self.cfg.commission_per_lot)

    def authorize_live(self, phrase: str) -> bool:
        if phrase.strip().upper() != LIVE_CONFIRMATION_PHRASE:
            return False
        self.auth_phrase = phrase.strip()
        self.live_authorized = True
        self.notifier("warning", "LIVE TRADING AUTHORIZED by operator")
        self._emit("live_authorized", {"at": datetime.now(timezone.utc).isoformat()})
        return True

    def initialize(self) -> bool:
        if self.cfg.mode is TradingMode.LIVE and not self.live_authorized:
            raise PermissionError("Live trading is disabled until explicit authorization is provided")
        try:
            ok = self.broker.connect()
        except BrokerUnavailable as e:
            self.last_error = str(e); log.error("broker unavailable: %s", e); return False
        if not ok:
            self.last_error = "broker connection failed"; return False
        # account + instrument discovery
        acct = self.broker.account()
        self.risk.state.day_start_equity = acct.equity or self.cfg.initial_capital
        self.risk.state.peak_equity = acct.equity or self.cfg.initial_capital
        available = self.broker.symbols()
        discovered = self.instruments.discover(available) if available else self.instruments.enabled()
        self.instruments = InstrumentManager([c if isinstance(c, InstrumentConfig) else c for c in discovered])
        # recover actual broker state before trading resumes
        rec = self.health.reconcile()
        self.open_tickets = {p.ticket for p in self.broker.positions()}
        self.risk.state.suspended = False
        self.risk.state.emergency_stop = False
        self.running = True
        self.started_at = datetime.now(timezone.utc).isoformat()
        log.info("Engine initialized: mode=%s broker=%s instruments=%s reconcile=%s",
                 self.cfg.mode.value, self.broker.name, len(self.instruments.enabled()), rec)
        self._emit("engine_started", {"mode": self.cfg.mode.value, "broker": self.broker.name,
                                      "instruments": [c.symbol for c in self.instruments.enabled()],
                                      "reconcile": rec})
        return True

    # ------------------------------------------------------------------ helpers
    def _info(self, symbol: str) -> SymbolInfo | None:
        info = self.broker.symbol_info(symbol)
        if info is None: return None
        try:
            t = self.broker.tick(symbol)
            if t and info.point:
                info.spread_points = round((t["ask"] - t["bid"]) / info.point, 2)
                info.bid, info.ask = t["bid"], t["ask"]
        except Exception:
            pass
        return info

    def _frames(self, symbol: str, cfg: InstrumentConfig):
        tf = cfg.timeframe
        htf_name = cfg.confirm_timeframes[-1] if cfg.confirm_timeframes else "H1"
        df = self.broker.rates(symbol, tf, 320)
        if df is None or len(df) < 60: return None, None, None
        df = prepare(df)
        htf_df = self.broker.rates(symbol, htf_name, 320)
        htf_prep = prepare(htf_df) if htf_df is not None and len(htf_df) > 60 else None
        htf_i = None
        if htf_prep is not None:
            htf_i = int(htf_prep.index.searchsorted(df.index[-1], side="right") - 1)
            htf_i = max(0, min(htf_i, len(htf_prep) - 1))
        return df, htf_prep, htf_i

    def _emit(self, kind: str, payload: dict):
        try: self.event_sink(kind, payload)
        except Exception: log.exception("event sink failed")

    # ------------------------------------------------------------------ cycle
    def cycle(self) -> dict:
        self.cycle_count += 1
        self.health.heartbeat()
        result = {"cycle": self.cycle_count, "signals": 0, "orders": 0, "errors": []}
        try:
            acct = self.broker.account()
            self.risk.roll_day(acct.equity or self.cfg.initial_capital)
            # 1. process protective exits for simulated broker
            if hasattr(self.broker, "check_sl_tp"):
                self.broker.check_sl_tp()
            self._collect_closed(acct)
            # 2. manage open positions (trailing / breakeven / time stop)
            self.positions.manage(lambda s: self._atr(s), on_event=self._position_event)
            # 3. scan
            self.scan_rows = self.scanner.scan()
            self.health.state.last_scan = time.time()
            # 4. evaluate strategies
            reviewing = time.time() < self._user_review_until
            if reviewing:
                result["awaiting_confirmation"] = True
            if not reviewing and not self.risk.state.emergency_stop and not self.risk.state.suspended:
                for cfg in self.instruments.enabled():
                    try:
                        produced = self._evaluate_symbol(cfg)
                        result["signals"] += len(produced)
                        for sig, snap in produced:
                            if self._process_signal(sig, snap, cfg):
                                result["orders"] += 1
                    except Exception as e:
                        log.exception("evaluation failed for %s", cfg.symbol)
                        result["errors"].append(f"{cfg.symbol}: {e}")
            # 5. equity curve point (throttled)
            now = time.time()
            if now - self._last_equity_point > 30:
                self.equity_curve.append({"t": datetime.now(timezone.utc).isoformat(), "equity": round(acct.equity, 2)})
                self.equity_curve = self.equity_curve[-2000:]
                self._last_equity_point = now
            self._emit("cycle", {"cycle": self.cycle_count, "signals": result["signals"], "orders": result["orders"]})
        except Exception as e:
            self.last_error = str(e)
            result["errors"].append(str(e))
            log.error("cycle error: %s\n%s", e, traceback.format_exc())
            self.notifier("error", f"Engine cycle error: {e}")
        return result

    # ------------------------------------------------------------------ propose / confirm
    def propose_trade(self, min_quality: float = 0.0) -> dict:
        """Search every enabled instrument and return the single best trade that clears every gate.

        Nothing is executed and nothing is reserved: this is the "show me what you would do" step.
        The engine re-validates everything at confirmation time, because prices move between the
        proposal and the click. The proposal expires quickly for the same reason.
        """
        out = {"ok": False, "reason": "", "proposal": None, "rejected": [], "scanned": 0,
               "setups": 0, "equity": 0.0, "mode": getattr(self.broker, "name", "paper")}
        try:
            acct = self.broker.account()
            out["equity"] = round(float(acct.equity), 2)
            self.risk.roll_day(acct.equity or self.cfg.initial_capital)
            if self.risk.state.emergency_stop:
                out["reason"] = ("The emergency stop is on, so no trade can be proposed. "
                                 "Switch it off in Settings when you are ready.")
                return out
            if self.risk.state.suspended:
                out["reason"] = "Trading is paused, so nothing will be proposed. Resume it to search again."
                return out
            open_positions = self.broker.positions()
            # the human is now in the loop: freeze autonomous entries while they think, so the free
            # slot cannot disappear between the search and the confirmation
            self._user_review_until = time.time() + self.proposal_ttl_sec
            self.news.reload_if_changed()
            out["news"] = self.news.status()
            out["limits"] = {
                "trades_today": self.risk.state.trades_today,
                "max_trades_per_day": self.cfg.risk.max_trades_per_day,
                "open_positions": len(open_positions),
                "max_open_positions": self.cfg.risk.max_open_positions,
            }
            self.scan_rows = self.scanner.scan()
            best = None
            for cfg in self.instruments.enabled():
                out["scanned"] += 1
                try:
                    produced = self._evaluate_symbol(cfg)
                except Exception as e:
                    log.exception("proposal evaluation failed for %s", cfg.symbol)
                    out["rejected"].append({"symbol": cfg.symbol, "reason": f"could not analyse: {e}"})
                    continue
                for sig, snap in produced:
                    out["setups"] += 1
                    info = self._info(sig.symbol)
                    if info is None:
                        out["rejected"].append({"symbol": sig.symbol, "reason": "no symbol specification"})
                        continue
                    news_reason = self.news.reason(sig.symbol)
                    if news_reason:
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "reason": news_reason})
                        continue
                    if sig.side is Side.SELL and not getattr(self.broker, "supports_short", True):
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "reason": "spot venue is long-only, so a short setup cannot be taken"})
                        continue
                    key = f"{sig.symbol}:{sig.strategy}"
                    if sig.bar_time and self._last_trade_key.get(key) == sig.bar_time:
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "reason": "this exact setup was already traded on this bar"})
                        continue
                    if self.cfg.ai_filter_enabled:
                        assessment = self.ai.assess(sig, snap, info, cfg)
                        sig.quality = assessment.quality
                        if not assessment.accepted:
                            out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                    "quality": round(assessment.quality, 1),
                                                    "reason": assessment.verdict + ": " +
                                                              "; ".join(assessment.conflicts or assessment.explanation[:2])})
                            continue
                    decision: RiskDecision = self.risk.validate(
                        sig, acct, info, open_positions, max_spread_points=cfg.max_spread_points)
                    if not decision.allowed:
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "quality": round(sig.quality, 1),
                                                "reason": decision.reason})
                        continue
                    if sig.quality < min_quality:
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "quality": round(sig.quality, 1),
                                                "reason": f"quality {sig.quality:.0f} below the {min_quality:.0f} floor"})
                        continue
                    sig.volume, sig.risk_amount = decision.volume, decision.risk_amount
                    cand = {"sig": sig, "snap": snap, "cfg": cfg, "info": info,
                            "checks": decision.checks, "assessment": assessment.to_dict()
                            if self.cfg.ai_filter_enabled else {}}
                    if best is None or sig.quality > best["sig"].quality:
                        best = cand
                    else:
                        out["rejected"].append({"symbol": sig.symbol, "strategy": sig.strategy,
                                                "quality": round(sig.quality, 1),
                                                "reason": "a higher-quality setup was found first"})
            if best is None:
                out["reason"] = ("No setup passed every check right now. That is a normal outcome — "
                                 "the filters reject far more than they accept.")
                self._user_review_until = 0.0     # nothing to review, so let the bot resume
                out["bot_holds_new_entries"] = False
                return out
            sig, info, acct = best["sig"], best["info"], acct
            pid = uuid.uuid4().hex[:12]
            tick = {}
            try:
                tick = self.broker.tick(sig.symbol) or {}
            except Exception:
                pass
            entry_now = float(tick.get("ask") if sig.side is Side.BUY else tick.get("bid")
                              or tick.get("last") or sig.entry or 0.0)
            risk_money = float(sig.risk_amount)
            # the desk check: what argues for and against this trade, from live data only
            try:
                from .research_brief import build_brief
                research = build_brief(sig, best["snap"], info, open_positions,
                                       venue=getattr(self.broker, "name", "paper"),
                                       live=bool(getattr(self.broker, "is_live", False)),
                                       news=self.news)
            except Exception as e:  # the brief must never block a trade
                log.warning("research brief failed: %s", e)
                research = None
            proposal = {
                "id": pid,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "expires_at": datetime.now(timezone.utc).timestamp() + self.proposal_ttl_sec,
                "symbol": sig.symbol,
                "side": sig.side.value,
                "strategy": sig.strategy,
                "timeframe": sig.timeframe,
                "quality": round(float(sig.quality), 1),
                "entry": round(float(sig.entry), 6),
                "entry_now": round(entry_now, 6),
                "stop_loss": round(float(sig.stop_loss), 6),
                "take_profit": round(float(sig.take_profit), 6),
                "volume": float(sig.volume),
                "risk_amount": round(risk_money, 2),
                "risk_pct": round(risk_money / acct.equity * 100, 3) if acct.equity else 0.0,
                "reward_amount": round(abs(sig.take_profit - sig.entry) / max(1e-12, abs(sig.entry - sig.stop_loss)) * risk_money, 2),
                "risk_reward": round(sig.risk_reward, 2),
                "confluence": list(sig.confluence)[:6],
                "reasons": list(sig.reasons)[:6],
                "checks": best["checks"],
                "assessment": best["assessment"],
                "spread_points": info.spread_points,
                "equity": round(float(acct.equity), 2),
                "venue": getattr(self.broker, "name", "paper"),
                "long_only_venue": not getattr(self.broker, "supports_short", True),
                "session": best["snap"].get("session", ""),
                "research": research,
            }
            with self._proposal_lock:
                now = datetime.now(timezone.utc).timestamp()
                self._proposals[pid] = {"proposal": proposal, "sig": sig, "snap": best["snap"],
                                        "cfg": best["cfg"], "created": now,
                                        "expires": now + self.proposal_ttl_sec, "used": False}
                for old in [k for k, v in self._proposals.items() if v["expires"] < now - 600]:
                    self._proposals.pop(old, None)
            self._user_review_until = time.time() + self.proposal_ttl_sec
            proposal["review_until"] = self._user_review_until
            proposal["bot_holds_new_entries"] = True
            self._emit("proposal", proposal)
            out.update(ok=True, proposal=proposal)
            return out
        except Exception as e:
            log.error("proposal failed: %s\n%s", e, traceback.format_exc())
            out["reason"] = f"the analysis could not run: {e}"
            return out

    def confirm_trade(self, proposal_id: str) -> dict:
        """Execute a previously proposed trade, re-validating everything first."""
        self._user_review_until = 0.0
        with self._proposal_lock:
            rec = self._proposals.get(proposal_id)
        if not rec:
            return {"ok": False, "reason": "that proposal no longer exists — search again"}
        if rec["used"]:
            return {"ok": False, "reason": "that trade was already placed; search again"}
        if datetime.now(timezone.utc).timestamp() > rec["expires"]:
            self._user_review_until = 0.0
            with self._proposal_lock:
                self._proposals.pop(proposal_id, None)
            return {"ok": False, "reason": "the offer expired before you confirmed — prices move, so search again"}
        sig: Signal = rec["sig"]
        # price guard: never fill far from what the user was shown
        try:
            tick = self.broker.tick(sig.symbol) or {}
            now_price = float(tick.get("ask") if sig.side is Side.BUY else tick.get("bid")
                              or tick.get("last") or 0.0)
        except Exception:
            now_price = 0.0
        stop_dist = abs(float(sig.entry) - float(sig.stop_loss))
        if now_price > 0 and stop_dist > 0:
            adverse = (now_price - sig.entry) if sig.side is Side.BUY else (sig.entry - now_price)
            if adverse > stop_dist * self.max_entry_drift:
                return {"ok": False,
                        "reason": (f"the price moved {adverse:.5f} against the setup since the search "
                                   f"(more than {self.max_entry_drift:.0%} of the stop distance). "
                                   "Search again for an honest entry.")}
        with self._proposal_lock:
            self._proposals[proposal_id]["used"] = True
        placed = self._process_signal(sig, rec["snap"], rec["cfg"])
        if not placed:
            return {"ok": False, "reason": sig.rejection_reason or "the trade was rejected at execution time",
                    "symbol": sig.symbol, "side": sig.side.value}
        return {"ok": True, "symbol": sig.symbol, "side": sig.side.value, "volume": sig.volume,
                "entry": sig.entry, "stop_loss": sig.stop_loss, "take_profit": sig.take_profit,
                "risk_amount": round(sig.risk_amount, 2),
                "ticket": self.open_tickets and max(self.open_tickets) if self.open_tickets else 0,
                "message": (f"Opened {sig.side.value} {sig.symbol} {sig.volume} with a stop at "
                            f"{sig.stop_loss} and a target at {sig.take_profit}.")}

    def cancel_trade(self, proposal_id: str) -> dict:
        self._user_review_until = 0.0
        with self._proposal_lock:
            rec = self._proposals.pop(proposal_id, None)
        return {"ok": bool(rec), "cancelled": bool(rec),
                "reason": "" if rec else "that proposal no longer exists"}

    def pending_proposals(self) -> list[dict]:
        now = datetime.now(timezone.utc).timestamp()
        with self._proposal_lock:
            return [v["proposal"] for v in self._proposals.values() if not v["used"] and v["expires"] > now]

    def _atr(self, symbol: str) -> float:
        try:
            cfg = self.instruments.get(symbol)
            df = self.broker.rates(symbol, cfg.timeframe if cfg else "M15", 120)
            if df is None or len(df) < 20: return 0.0
            from .indicators import atr as atr_fn
            return float(atr_fn(df).iloc[-1])
        except Exception:
            return 0.0

    def _position_event(self, kind, payload):
        self._emit(kind, payload)

    def _collect_closed(self, acct):
        if not hasattr(self.broker, "closed_trades"): return
        trades = self.broker.closed_trades()
        new = trades[self._closed_cursor:]
        self._closed_cursor = len(trades)
        for t in new:
            self.closed_trades.append(t)
            self.risk.on_trade_closed(t["profit"])
            self.open_tickets.discard(t["ticket"])
            self._emit("trade_closed", t)
            self.notifier("info", f"Closed {t['symbol']} {t['side']} {t['volume']} PnL {t['profit']}")
        if new:
            self.equity_curve.append({"t": datetime.now(timezone.utc).isoformat(), "equity": round(acct.equity, 2)})

    def _evaluate_symbol(self, cfg: InstrumentConfig) -> list[tuple[Signal, dict]]:
        if self.cfg.session_filter_enabled and not is_market_open(cfg.sessions, cfg.asset_class):
            return []
        info = self._info(cfg.symbol)
        if info is None: return []
        if cfg.asset_class and info.asset_class == "forex" and False: pass
        df, htf_prep, htf_i = self._frames(cfg.symbol, cfg)
        if df is None: return []
        snap = snapshot_at(df, len(df) - 1, htf_prep, htf_i)
        snap["spread_points"] = info.spread_points
        snap["session"] = current_session()
        out = []
        for strat in self.strategies:
            if len(df) < strat.min_bars: continue
            try:
                sig = strat.evaluate(cfg.symbol, snap, info, cfg)
            except Exception as e:
                log.warning("strategy %s error on %s: %s", strat.name, cfg.symbol, e)
                continue
            if sig is None: continue
            self._record_signal(sig)
            out.append((sig, snap))
        out.sort(key=lambda x: x[0].quality, reverse=True)
        return out

    def _record_signal(self, sig: Signal):
        rec = sig.to_dict()
        # one record per (symbol, strategy, bar) to keep the feed readable
        key = f"{rec.get('symbol')}:{rec.get('strategy')}:{rec.get('bar_time')}"
        if key in self._recent_signal_keys:
            return
        self._recent_signal_keys.append(key)
        self.signals.appendleft(rec)
        self._emit("signal", rec)

    def _process_signal(self, sig: Signal, snap: dict, cfg: InstrumentConfig) -> bool:
        # venue capability gate: a spot exchange cannot short, so SELL setups are skipped, not faked
        if sig.side is Side.SELL and not getattr(self.broker, "supports_short", True):
            sig.status = SignalStatus.REJECTED
            sig.rejection_reason = (f"{self.broker.name} is long-only: short signals are not executable "
                                    f"on a spot venue")
            self._update_signal(sig, {"venue": "spot_long_only"})
            return False
        # scheduled-event blackout: a rate decision can jump any stop. Skip the entry entirely.
        news_reason = self.news.reason(sig.symbol)
        if news_reason:
            sig.status = SignalStatus.REJECTED
            sig.rejection_reason = news_reason
            self._update_signal(sig, {"news_blackout": True})
            return False
        # duplicate-order prevention: never act twice on the same bar for the same setup
        key = f"{sig.symbol}:{sig.strategy}"
        if sig.bar_time and self._last_trade_key.get(key) == sig.bar_time:
            return False
        info = self._info(sig.symbol)
        acct = self.broker.account()
        # AI filter (can only reject/downgrade)
        if self.cfg.ai_filter_enabled:
            assessment = self.ai.assess(sig, snap, info, cfg)
            sig.quality = assessment.quality
            if not assessment.accepted:
                sig.status = SignalStatus.REJECTED
                sig.rejection_reason = assessment.verdict + ": " + "; ".join(assessment.conflicts or assessment.explanation[:2])
                self._update_signal(sig, assessment.to_dict())
                return False
        # Risk gate = final authority
        open_positions = self.broker.positions()
        decision: RiskDecision = self.risk.validate(sig, acct, info, open_positions,
                                                    max_spread_points=cfg.max_spread_points)
        if not decision.allowed:
            sig.status = SignalStatus.REJECTED
            sig.rejection_reason = decision.reason
            self._update_signal(sig, {"risk": decision.checks, "reason": decision.reason})
            self.notifier("warning", f"Trade rejected ({sig.symbol} {sig.strategy}): {decision.reason}")
            return False
        sig.volume = decision.volume
        sig.risk_amount = decision.risk_amount
        # execution
        res = self.broker.market_order(sig.symbol, sig.side, decision.volume, sig.stop_loss,
                                       sig.take_profit, comment=sig.strategy[:26], magic=self.magic)
        order_rec = {"ticket": res.ticket, "symbol": sig.symbol, "side": sig.side.value,
                     "volume": decision.volume, "price": res.price, "sl": sig.stop_loss, "tp": sig.take_profit,
                     "strategy": sig.strategy, "ok": res.ok, "retcode": res.retcode, "message": res.message,
                     "request": res.request, "time": datetime.now(timezone.utc).isoformat()}
        self.orders.appendleft(order_rec)
        self._emit("order", order_rec)
        if not res.ok:
            sig.status = SignalStatus.REJECTED
            sig.rejection_reason = f"broker rejected: {res.message} (retcode {res.retcode})"
            self._update_signal(sig, {"execution": order_rec})
            self.notifier("error", f"Broker rejected order {sig.symbol}: {res.message}")
            return False
        self.risk.register_trade()
        self.open_tickets.add(res.ticket)
        self._last_trade_key[key] = sig.bar_time
        sig.status = SignalStatus.ACCEPTED
        sig.rejection_reason = ""
        self._update_signal(sig, {"execution": order_rec, "risk": decision.checks})
        self.notifier("info", f"Opened {sig.side.value} {sig.symbol} vol {decision.volume} @ {res.price} "
                              f"SL {sig.stop_loss} TP {sig.take_profit} (risk {decision.risk_amount})")
        return True

    def _update_signal(self, sig: Signal, extra: dict):
        for rec in self.signals:
            if rec.get("created_at") == sig.created_at and rec.get("symbol") == sig.symbol and rec.get("strategy") == sig.strategy:
                rec.update(sig.to_dict()); rec.update(extra); break
        self._emit("signal_update", {**sig.to_dict(), **extra})

    # ------------------------------------------------------------------ controls
    def emergency_stop(self, reason="operator emergency stop") -> dict:
        self.risk.emergency_stop(reason)
        closed = self.close_all("emergency_stop")
        self._emit("emergency_stop", {"reason": reason, "closed": len(closed)})
        return {"ok": True, "reason": reason, "closed": closed}

    def close_all(self, reason="manual close all") -> list[dict]:
        closed = []
        for pos in self.broker.positions():
            res = self.broker.close_position(pos.ticket)
            rec = {"ticket": pos.ticket, "symbol": pos.symbol, "ok": res.ok, "message": res.message, "reason": reason}
            closed.append(rec)
            self.open_tickets.discard(pos.ticket)
            self._emit("position_closed", rec)
        self._collect_closed(self.broker.account())
        return closed

    def suspend(self, on: bool = True) -> dict:
        self.risk.state.suspended = on
        self._emit("suspension", {"suspended": on})
        return {"suspended": on}

    def resume(self) -> dict:
        self.risk.resume()
        self._emit("resumed", {})
        return {"suspended": False, "emergency_stop": False}

    # ------------------------------------------------------------------ runtime
    def _loop(self):
        while not self._stop.is_set():
            started = time.time()
            self.cycle()
            elapsed = time.time() - started
            self._stop.wait(max(1.0, self.cfg.scan_interval_sec - elapsed))
        self.running = False

    def start_background(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="bomeki-engine", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread: self._thread.join(timeout=10)
        self.running = False
        try: self.broker.shutdown()
        except Exception: pass

    # ------------------------------------------------------------------ reporting
    def stats(self) -> dict:
        s = stats_from_trades(self.closed_trades, self.cfg.initial_capital)
        acct = self.broker.account() if self.broker.connected else None
        if acct:
            s["total_profit"] = round(acct.equity - self.cfg.initial_capital, 2)
        return s

    def snapshot(self) -> dict:
        try:
            acct = self.broker.account()
            positions = [p.to_dict() for p in self.broker.positions()]
            positions_builder = _positions_view(self.broker)
        except Exception as e:
            return {"connected": False, "error": str(e), "mode": self.cfg.mode.value}
        stats = self.stats()
        out = {
            "connected": self.broker.connected,
            "mode": self.cfg.mode.value,
            "broker": self.broker.name,
            "data_source": "mt5" if self.broker.name == "MetaTrader5" else (
                           "paper-mt5" if getattr(self.broker, "feed", None) and self.broker.feed.name == "MetaTrader5"
                           else "synthetic-simulation"),
            "simulated": self.broker.name != "MetaTrader5",
            "live_authorized": self.live_authorized,
            "running": self.running,
            "cycle": self.cycle_count,
            "server_time": datetime.now(timezone.utc).isoformat(),
            "session": current_session(),
            "account": acct.to_dict(),
            "markets": self.scan_rows,
            "positions": positions_builder,
            "signals": list(self.signals)[:40],
            "orders": list(self.orders)[:30],
            "closed_trades": self.closed_trades[-100:],
            "equity_curve": self.equity_curve[-500:],
            "performance": stats,
            "news": self.news.status(),
            "risk": self.risk.status(acct),
            "health": self.health.check() if self.running else {"healthy": self.broker.connected},
            "config": {
                "risk_per_trade_pct": self.cfg.risk.risk_per_trade_pct,
                "max_daily_loss_pct": self.cfg.risk.max_daily_loss_pct,
                "max_open_positions": self.cfg.risk.max_open_positions,
                "max_trades_per_day": self.cfg.risk.max_trades_per_day,
                "max_drawdown_pct": self.cfg.risk.max_drawdown_pct,
                "min_risk_reward": self.cfg.risk.min_risk_reward,
                "ai_filter_enabled": self.cfg.ai_filter_enabled,
                "min_signal_quality": self.cfg.min_signal_quality,
                "scan_interval_sec": self.cfg.scan_interval_sec,
                "awaiting_confirmation": time.time() < self._user_review_until,
                "strategies": [s.name for s in self.strategies],
                "instruments": [{"symbol": c.symbol, "asset_class": c.asset_class, "enabled": c.enabled,
                                 "timeframe": c.timeframe, "max_spread_points": c.max_spread_points,
                                 "sessions": c.sessions} for c in self.instruments.configs.values()],
            },
            "last_error": self.last_error,
        }
        return out


def _positions_view(broker) -> list[dict]:
    rows = []
    for p in broker.positions():
        d = p.to_dict()
        info = broker.symbol_info(p.symbol)
        d["risk_distance"] = round(abs(p.entry_price - p.stop_loss), info.digits) if info else 0
        d["rr"] = round(abs(p.take_profit - p.entry_price) / abs(p.entry_price - p.stop_loss), 2) \
            if info and abs(p.entry_price - p.stop_loss) > 0 else 0
        # money at stake if this position hits its stop — used by the plain-language "worst case" line
        if info and info.tick_size > 0:
            d["risk_amount"] = round(d["risk_distance"] / info.tick_size * info.tick_value * p.volume, 2)
        else:
            d["risk_amount"] = 0.0
        rows.append(d)
    return rows
