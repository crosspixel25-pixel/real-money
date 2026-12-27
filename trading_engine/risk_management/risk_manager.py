"""Highest-priority module: every order must pass through RiskManager.validate()."""
from __future__ import annotations
import math
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from ..config import RiskConfig
from ..models import AccountState, Position, RiskDecision, Signal, SymbolInfo, Side


@dataclass
class RiskState:
    day: date = field(default_factory=lambda: datetime.now(timezone.utc).date())
    day_start_equity: float = 0.0
    trades_today: int = 0
    realised_pnl_today: float = 0.0
    peak_equity: float = 0.0
    suspended: bool = False
    emergency_stop: bool = False
    daily_lock_reason: str = ""
    notes: list = field(default_factory=list)


class RiskManager:
    def __init__(self, cfg: RiskConfig, info_provider=None):
        self.cfg = cfg
        self.state = RiskState()
        self.info_provider = info_provider  # callable(symbol)->SymbolInfo

    # ---------- state ----------
    def roll_day(self, equity: float, now=None):
        today = (now or datetime.now(timezone.utc)).date()
        if self.state.day != today:
            self.state.day = today
            self.state.day_start_equity = equity
            self.state.trades_today = 0
            self.state.realised_pnl_today = 0.0
            self.state.daily_lock_reason = ""

    def on_trade_closed(self, pnl: float):
        self.state.realised_pnl_today += pnl

    def register_trade(self):
        self.state.trades_today += 1

    def emergency_stop(self, reason="manual emergency stop"):
        self.state.emergency_stop = True
        self.state.daily_lock_reason = reason
        self.state.notes.append(f"{datetime.now(timezone.utc).isoformat()} EMERGENCY STOP: {reason}")

    def resume(self):
        self.state.emergency_stop = False
        self.state.suspended = False
        self.state.daily_lock_reason = ""

    # ---------- sizing ----------
    def position_size(self, account: AccountState, info: SymbolInfo, signal: Signal) -> RiskDecision:
        """Volume from equity, SL distance, tick size/value and broker volume constraints.
        Never raises volume above the risk budget to satisfy broker minimums - it skips instead."""
        checks = {}
        sl_dist = abs(signal.entry - signal.stop_loss)
        if sl_dist <= 0:
            return RiskDecision(False, "stop-loss distance is zero", checks={"sl_distance": False})
        risk_budget = account.equity * self.cfg.risk_per_trade_pct / 100.0
        checks["risk_budget"] = round(risk_budget, 4)
        risk_per_lot = (sl_dist / info.tick_size) * info.tick_value
        if risk_per_lot <= 0:
            return RiskDecision(False, "cannot derive risk per lot (bad symbol metadata)", checks=checks)
        raw = risk_budget / risk_per_lot
        steps = math.floor((raw + 1e-9) / info.volume_step) if info.volume_step else 0
        volume = round(steps * info.volume_step, 8) if steps >= 1 else 0.0
        checks["risk_per_lot"] = round(risk_per_lot, 4)
        checks["raw_volume"] = round(raw, 6)
        checks["volume"] = volume
        if volume < info.volume_min:
            return RiskDecision(False,
                f"min broker volume {info.volume_min} would risk "
                f"{info.volume_min*risk_per_lot:.4f} > budget {risk_budget:.4f} "
                f"({self.cfg.risk_per_trade_pct}% of equity) - trade skipped, risk never increased",
                volume=0.0, checks=checks)
        if volume > info.volume_max:
            volume = info.volume_max
        # exchange minimum-notional rule (Binance MIN_NOTIONAL / NOTIONAL filter)
        if getattr(info, "min_notional", 0):
            notional = volume * signal.entry
            checks["notional"] = round(notional, 4)
            checks["min_notional"] = info.min_notional
            if notional + 1e-9 < info.min_notional:
                return RiskDecision(False,
                    f"order notional {notional:.4f} below exchange minimum {info.min_notional} "
                    f"(would require {info.min_notional / signal.entry:.8f} units) - trade skipped, "
                    f"risk never increased", volume=0.0, checks=checks)
        # margin sanity: notional must be coverable with free margin using leverage estimate
        notional = volume * info.contract_size * signal.entry
        est_margin = notional / max(1, account.leverage)
        checks["est_margin"] = round(est_margin, 4)
        if est_margin > account.free_margin * 0.8:
            return RiskDecision(False,
                f"estimated margin {est_margin:.2f} exceeds 80% of free margin {account.free_margin:.2f}",
                volume=0.0, checks=checks)
        risk_amount = volume * risk_per_lot
        return RiskDecision(True, "ok", volume=volume, risk_amount=round(risk_amount, 4), checks=checks)

    # ---------- gate ----------
    def validate(self, signal: Signal, account: AccountState, info: SymbolInfo,
                 open_positions: list[Position], now=None, max_spread_points: float | None = None) -> RiskDecision:
        cfg = self.cfg
        checks: dict = {}
        self.roll_day(account.equity, now)

        if self.state.emergency_stop:
            return RiskDecision(False, f"emergency stop active ({self.state.daily_lock_reason})", checks={"emergency_stop": False})
        if self.state.suspended:
            return RiskDecision(False, "trading suspended by operator", checks={"suspended": False})
        checks["emergency_stop"] = True; checks["suspended"] = True

        # daily loss lock
        day_pnl = account.equity - self.state.day_start_equity if self.state.day_start_equity else 0.0
        day_pnl += self.state.realised_pnl_today if self.state.day_start_equity else 0.0
        daily_loss_pct = (-day_pnl / self.state.day_start_equity * 100) if self.state.day_start_equity and day_pnl < 0 else 0.0
        checks["daily_loss_pct"] = round(daily_loss_pct, 3)
        if self.state.day_start_equity and daily_loss_pct >= cfg.max_daily_loss_pct:
            self.state.daily_lock_reason = f"daily loss {daily_loss_pct:.2f}% >= limit {cfg.max_daily_loss_pct}%"
            return RiskDecision(False, "DAILY LOSS LOCK: " + self.state.daily_lock_reason, checks=checks)

        # drawdown lock
        self.state.peak_equity = max(self.state.peak_equity, account.equity, account.peak_equity)
        dd = ((self.state.peak_equity - account.equity) / self.state.peak_equity * 100) if self.state.peak_equity else 0.0
        checks["drawdown_pct"] = round(dd, 3)
        if dd >= cfg.max_drawdown_pct:
            self.state.daily_lock_reason = f"drawdown {dd:.2f}% >= limit {cfg.max_drawdown_pct}%"
            return RiskDecision(False, "DRAWDOWN LOCK: " + self.state.daily_lock_reason, checks=checks)

        # counts
        checks["open_positions"] = len(open_positions)
        if len(open_positions) >= cfg.max_open_positions:
            return RiskDecision(False, f"max open positions reached ({cfg.max_open_positions})", checks=checks)
        checks["trades_today"] = self.state.trades_today
        if self.state.trades_today >= cfg.max_trades_per_day:
            return RiskDecision(False, f"max trades per day reached ({cfg.max_trades_per_day})", checks=checks)

        # duplicate prevention: same symbol already open
        if any(p.symbol == signal.symbol for p in open_positions):
            return RiskDecision(False, f"position already open on {signal.symbol}", checks=checks)
        checks["duplicate_check"] = True

        # stop-loss required
        if cfg.require_stop_loss and not signal.stop_loss:
            return RiskDecision(False, "stop-loss is mandatory", checks=checks)
        if signal.side is Side.BUY and not (signal.stop_loss < signal.entry < signal.take_profit):
            return RiskDecision(False, "invalid BUY SL/TP ordering", checks=checks)
        if signal.side is Side.SELL and not (signal.take_profit < signal.entry < signal.stop_loss):
            return RiskDecision(False, "invalid SELL SL/TP ordering", checks=checks)
        checks["sl_tp_order"] = True

        # broker stops level
        min_dist = info.stops_level_points * info.point
        if min_dist > 0:
            if abs(signal.entry - signal.stop_loss) < min_dist or abs(signal.take_profit - signal.entry) < min_dist:
                return RiskDecision(False, f"SL/TP closer than broker stops level ({info.stops_level_points} points)", checks=checks)
        checks["broker_stops_level"] = True

        # risk/reward
        rr = round(signal.risk_reward, 4)
        checks["risk_reward"] = round(rr, 2)
        if rr + 1e-6 < cfg.min_risk_reward:
            return RiskDecision(False, f"risk/reward {rr:.2f} below minimum {cfg.min_risk_reward}", checks=checks)

        # spread gate (instrument specific)
        checks["spread_points"] = round(info.spread_points, 2)
        if max_spread_points is not None:
            checks["max_spread_points"] = max_spread_points
            if info.spread_points > max_spread_points:
                return RiskDecision(False,
                    f"spread {info.spread_points:.1f} pts exceeds instrument limit {max_spread_points} pts", checks=checks)

        # sizing
        dec = self.position_size(account, info, signal)
        dec.checks.update(checks)
        return dec

    def status(self, account: AccountState) -> dict:
        day_pnl = account.equity - self.state.day_start_equity if self.state.day_start_equity else 0.0
        peak = max(self.state.peak_equity, account.equity)
        dd = ((peak - account.equity)/peak*100) if peak else 0.0
        return {
            "risk_per_trade_pct": self.cfg.risk_per_trade_pct,
            "max_daily_loss_pct": self.cfg.max_daily_loss_pct,
            "max_drawdown_pct": self.cfg.max_drawdown_pct,
            "max_open_positions": self.cfg.max_open_positions,
            "max_trades_per_day": self.cfg.max_trades_per_day,
            "min_risk_reward": self.cfg.min_risk_reward,
            "trades_today": self.state.trades_today,
            "day_pnl": round(day_pnl, 2),
            "drawdown_pct": round(dd, 3),
            "peak_equity": round(peak, 2),
            "daily_lock": self.state.daily_lock_reason or None,
            "emergency_stop": self.state.emergency_stop,
            "suspended": self.state.suspended,
        }
