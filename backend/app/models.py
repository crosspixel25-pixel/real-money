"""PostgreSQL schema (SQLAlchemy). JSON columns keep broker payloads auditable."""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint, Index)
from sqlalchemy.orm import relationship
from .database import Base


def now(): return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(120), default="")
    role = Column(String(20), default="trader")          # trader | admin
    is_active = Column(Boolean, default=True)
    live_trading_allowed = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=now)
    last_login_at = Column(DateTime(timezone=True))
    broker_accounts = relationship("BrokerAccount", back_populates="user", cascade="all, delete-orphan")
    risk_configs = relationship("RiskConfig", back_populates="user", cascade="all, delete-orphan")


class BrokerAccount(Base):
    __tablename__ = "broker_accounts"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    label = Column(String(80), default="MT5 Demo")
    venue = Column(String(30), default="paper")       # paper | mt5 | binance_spot | binance_futures
    broker = Column(String(120), default="")
    server = Column(String(120), default="")
    login = Column(Integer, default=0)
    credentials_enc = Column(Text, default="")        # Fernet-encrypted password / API secret
    api_key_enc = Column(Text, default="")            # Fernet-encrypted API key (Binance)
    testnet = Column(Boolean, default=False)          # Binance testnet
    leverage = Column(Integer, default=1)             # futures leverage (1 = no leverage)
    quote_asset = Column(String(12), default="USDT")
    is_selected = Column(Boolean, default=False)      # the account the engine trades
    terminal_path = Column(String(255), default="")
    account_type = Column(String(20), default="demo")  # demo | real
    currency = Column(String(8), default="USD")
    leverage = Column(Integer, default=500)
    is_active = Column(Boolean, default=True)
    inverter_warning_ack = Column(Boolean, default=False)  # acknowledges "no withdrawal rights requested"
    created_at = Column(DateTime(timezone=True), default=now)
    user = relationship("User", back_populates="broker_accounts")


class Instrument(Base):
    __tablename__ = "trading_instruments"
    id = Column(Integer, primary_key=True)
    symbol = Column(String(40), unique=True, nullable=False, index=True)
    asset_class = Column(String(20), default="forex")
    digits = Column(Integer, default=5)
    point = Column(Float, default=0.00001)
    tick_size = Column(Float, default=0.00001)
    tick_value = Column(Float, default=1.0)
    contract_size = Column(Float, default=100000.0)
    volume_min = Column(Float, default=0.01)
    volume_max = Column(Float, default=100.0)
    volume_step = Column(Float, default=0.01)
    max_spread_points = Column(Float, default=30.0)
    enabled = Column(Boolean, default=True)
    timeframe = Column(String(8), default="M15")
    sessions = Column(JSON, default=list)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)


class Strategy(Base):
    __tablename__ = "trading_strategies"
    id = Column(Integer, primary_key=True)
    name = Column(String(60), unique=True, nullable=False)
    description = Column(Text, default="")
    enabled = Column(Boolean, default=True)
    params = Column(JSON, default=dict)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)


class TradingSignal(Base):
    __tablename__ = "trading_signals"
    id = Column(Integer, primary_key=True)
    symbol = Column(String(40), index=True)
    side = Column(String(6))
    strategy = Column(String(60))
    timeframe = Column(String(8))
    entry = Column(Float); stop_loss = Column(Float); take_profit = Column(Float)
    quality = Column(Float, default=0.0)
    risk_reward = Column(Float, default=0.0)
    status = Column(String(20), default="accepted")
    rejection_reason = Column(Text, default="")
    reasons = Column(JSON, default=list)
    confluence = Column(JSON, default=list)
    conflicts = Column(JSON, default=list)
    indicators = Column(JSON, default=dict)
    ai_assessment = Column(JSON, default=dict)
    risk_checks = Column(JSON, default=dict)
    volume = Column(Float, default=0.0)
    risk_amount = Column(Float, default=0.0)
    bar_time = Column(String(40), default="")
    created_at = Column(DateTime(timezone=True), default=now, index=True)


class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    ticket = Column(Integer, index=True, default=0)
    symbol = Column(String(40), index=True)
    side = Column(String(6))
    volume = Column(Float, default=0.0)
    price = Column(Float, default=0.0)
    sl = Column(Float, default=0.0); tp = Column(Float, default=0.0)
    strategy = Column(String(60), default="")
    ok = Column(Boolean, default=False)
    retcode = Column(Integer, default=0)
    message = Column(Text, default="")
    request = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=now, index=True)


class OpenPosition(Base):
    __tablename__ = "open_positions"
    id = Column(Integer, primary_key=True)
    ticket = Column(Integer, unique=True, index=True)
    symbol = Column(String(40), index=True)
    side = Column(String(6))
    volume = Column(Float)
    entry_price = Column(Float)
    stop_loss = Column(Float)
    take_profit = Column(Float)
    current_price = Column(Float, default=0.0)
    profit = Column(Float, default=0.0)
    strategy = Column(String(60), default="")
    opened_at = Column(DateTime(timezone=True), default=now)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)


class ClosedPosition(Base):
    __tablename__ = "closed_positions"
    id = Column(Integer, primary_key=True)
    ticket = Column(Integer, index=True)
    symbol = Column(String(40), index=True)
    side = Column(String(6))
    volume = Column(Float)
    entry_price = Column(Float)
    exit_price = Column(Float)
    profit = Column(Float)
    r_multiple = Column(Float, default=0.0)
    strategy = Column(String(60), default="")
    reason = Column(String(40), default="")
    opened_at = Column(DateTime(timezone=True))
    closed_at = Column(DateTime(timezone=True), default=now, index=True)


class TradingHistory(Base):
    """Append-only audit of every decision the engine made, accepted or rejected."""
    __tablename__ = "trading_history"
    id = Column(Integer, primary_key=True)
    kind = Column(String(30), index=True)     # signal | order | position | risk | system
    symbol = Column(String(40), default="")
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=now, index=True)


class RiskConfig(Base):
    __tablename__ = "risk_configs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name = Column(String(60), default="default")
    risk_per_trade_pct = Column(Float, default=0.25)
    max_daily_loss_pct = Column(Float, default=1.0)
    max_open_positions = Column(Integer, default=1)
    max_trades_per_day = Column(Integer, default=3)
    max_drawdown_pct = Column(Float, default=5.0)
    min_risk_reward = Column(Float, default=2.0)
    require_stop_loss = Column(Boolean, default=True)
    active = Column(Boolean, default=True)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)
    user = relationship("User", back_populates="risk_configs")
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_risk_user_name"),)


class AccountPerformance(Base):
    __tablename__ = "account_performance"
    id = Column(Integer, primary_key=True)
    snapshot_at = Column(DateTime(timezone=True), default=now, index=True)
    balance = Column(Float, default=0.0)
    equity = Column(Float, default=0.0)
    free_margin = Column(Float, default=0.0)
    floating_pnl = Column(Float, default=0.0)
    realised_pnl = Column(Float, default=0.0)
    drawdown_pct = Column(Float, default=0.0)
    open_positions = Column(Integer, default=0)
    trades_today = Column(Integer, default=0)


class SystemLog(Base):
    __tablename__ = "system_logs"
    id = Column(Integer, primary_key=True)
    level = Column(String(12), default="info", index=True)
    source = Column(String(40), default="engine")
    message = Column(Text)
    context = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=now, index=True)


class AppSetting(Base):
    __tablename__ = "application_settings"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, default=0)
    key = Column(String(80), index=True)
    value = Column(JSON, default=dict)
    updated_at = Column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_setting_user_key"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True, default=0)
    action = Column(String(80), index=True)
    ip = Column(String(60), default="")
    user_agent = Column(String(255), default="")
    detail = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=now, index=True)


class UserSession(Base):
    __tablename__ = "user_sessions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, index=True)
    jti = Column(String(64), unique=True, index=True)
    ip = Column(String(60), default="")
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=now)
    expires_at = Column(DateTime(timezone=True))


Index("ix_history_kind_time", TradingHistory.kind, TradingHistory.created_at)
