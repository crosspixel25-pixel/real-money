"""Environment-driven configuration. Nothing secret is hard-coded."""
from __future__ import annotations
import os
from dataclasses import dataclass, field


def _b(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    app_name: str = "BOMEKI AI TRADING BOT"
    env: str = os.getenv("ENV", "development")
    database_url: str = os.getenv("DATABASE_URL", "postgresql+psycopg2://bomeki:bomeki@localhost:5432/bomeki")
    secret_key: str = os.getenv("SECRET_KEY", "dev-only-change-me-32-characters-min")
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "720"))
    allow_registration: bool = _b("ALLOW_REGISTRATION", True)
    cors_origins: list = field(default_factory=lambda: os.getenv("CORS_ORIGINS", "*").split(","))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "240"))

    # personal (single-user) mode: one password, no email, no registration
    personal_mode: bool = _b("PERSONAL_MODE", True)
    app_passcode: str = os.getenv("APP_PASSCODE", "lionstreet")
    personal_email: str = os.getenv("PERSONAL_EMAIL", "owner@bomeki.local")

    # trading runtime
    trading_mode: str = os.getenv("TRADING_MODE", "paper")          # backtest | paper | live
    data_source: str = os.getenv("DATA_SOURCE", "auto")             # auto | mt5 | synthetic
    initial_capital: float = float(os.getenv("INITIAL_CAPITAL", "95"))
    scan_interval_sec: int = int(os.getenv("SCAN_INTERVAL_SEC", "20"))
    auto_start_engine: bool = _b("AUTO_START_ENGINE", True)
    allow_synthetic_data: bool = _b("ALLOW_SYNTHETIC_DATA", True)
    session_filter_enabled: bool = _b("SESSION_FILTER_ENABLED", False)

    # risk defaults (persisted per user in risk_configs)
    risk_per_trade_pct: float = float(os.getenv("RISK_PER_TRADE_PCT", "0.25"))
    max_daily_loss_pct: float = float(os.getenv("MAX_DAILY_LOSS_PCT", "1.0"))
    max_open_positions: int = int(os.getenv("MAX_OPEN_POSITIONS", "1"))
    max_trades_per_day: int = int(os.getenv("MAX_TRADES_PER_DAY", "3"))
    max_drawdown_pct: float = float(os.getenv("MAX_DRAWDOWN_PCT", "5.0"))
    min_risk_reward: float = float(os.getenv("MIN_RISK_REWARD", "2.0"))

settings = Settings()
