"""Canonical data structures shared by live, paper and backtest paths."""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Optional


class Side(str, Enum):
    BUY="BUY"; SELL="SELL"
    @property
    def sign(self): return 1 if self is Side.BUY else -1


class SignalStatus(str, Enum):
    ACCEPTED="accepted"; REJECTED="rejected"; FILTERED="filtered"


@dataclass
class SymbolInfo:
    symbol: str
    digits: int = 5
    point: float = 0.00001
    tick_size: float = 0.00001
    tick_value: float = 1.0          # account currency per tick per 1.0 lot
    contract_size: float = 100000.0
    volume_min: float = 0.01
    volume_max: float = 100.0
    volume_step: float = 0.01
    stops_level_points: int = 0
    freeze_level_points: int = 0
    min_notional: float = 0.0
    max_notional: float = 0.0
    asset_class: str = "forex"
    spread_points: float = 10.0
    bid: float = 0.0
    ask: float = 0.0
    trade_mode: str = "full"

    def spread_cost_per_lot(self) -> float:
        return (self.spread_points * self.point / self.tick_size) * self.tick_value

    def to_dict(self): return asdict(self)


@dataclass
class AccountState:
    login: int = 0
    server: str = ""
    currency: str = "USD"
    balance: float = 0.0
    equity: float = 0.0
    margin: float = 0.0
    free_margin: float = 0.0
    margin_level: float = 0.0
    leverage: int = 500
    mode: str = "demo"
    peak_equity: float = 0.0

    def __post_init__(self):
        if not self.peak_equity:
            self.peak_equity = max(self.equity, self.balance)

    def to_dict(self): return asdict(self)


@dataclass
class Signal:
    symbol: str
    side: Side
    strategy: str
    timeframe: str
    entry: float
    stop_loss: float
    take_profit: float
    quality: float = 0.0
    confluence: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    indicators: dict = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    bar_time: str = ""
    status: SignalStatus = SignalStatus.ACCEPTED
    rejection_reason: str = ""
    risk_amount: float = 0.0
    volume: float = 0.0

    @property
    def risk_reward(self) -> float:
        risk=abs(self.entry-self.stop_loss); reward=abs(self.take_profit-self.entry)
        return reward/risk if risk>0 else 0.0

    def to_dict(self): 
        d=asdict(self); d["side"]=self.side.value; d["status"]=self.status.value
        d["risk_reward"]=round(self.risk_reward,2); return d


@dataclass
class Position:
    ticket: int
    symbol: str
    side: Side
    volume: float
    entry_price: float
    stop_loss: float
    take_profit: float
    open_time: str
    current_price: float = 0.0
    profit: float = 0.0
    strategy: str = ""
    comment: str = ""
    magic: int = 20260101
    swap: float = 0.0

    @property
    def duration_sec(self) -> float:
        try:
            t=datetime.fromisoformat(self.open_time.replace("Z","+00:00"))
            return (datetime.now(timezone.utc)-t).total_seconds()
        except Exception:
            return 0.0

    def to_dict(self):
        d=asdict(self); d["side"]=self.side.value; d["duration_sec"]=int(self.duration_sec); return d


@dataclass
class RiskDecision:
    allowed: bool
    reason: str = ""
    volume: float = 0.0
    risk_amount: float = 0.0
    checks: dict = field(default_factory=dict)


@dataclass
class ExecutionResult:
    ok: bool
    ticket: int = 0
    price: float = 0.0
    volume: float = 0.0
    retcode: int = 0
    message: str = ""
    request: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
