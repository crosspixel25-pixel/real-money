from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
import os

class TradingMode(str, Enum):
    BACKTEST="backtest"; PAPER="paper"; LIVE="live"

@dataclass
class RiskConfig:
    risk_per_trade_pct: float = 0.25
    max_daily_loss_pct: float = 1.0
    max_open_positions: int = 1
    max_trades_per_day: int = 3
    max_drawdown_pct: float = 5.0
    min_risk_reward: float = 2.0
    require_stop_loss: bool = True
    def __post_init__(self):
        assert 0 < self.risk_per_trade_pct <= 2, "risk_per_trade_pct must be (0,2]"
        assert 0 < self.max_daily_loss_pct <= 5
        assert self.max_open_positions >= 1
        assert self.max_trades_per_day >= 1

@dataclass
class InstrumentConfig:
    symbol: str
    asset_class: str = "forex"  # forex|metal|crypto|index|stock
    enabled: bool = True
    max_spread_points: float = 30.0
    atr_multiplier_sl: float = 1.5
    atr_multiplier_tp: float = 3.0
    min_atr_pct: float = 0.0005
    max_atr_pct: float = 0.05
    sessions: list[str] = field(default_factory=lambda: ["london","new_york"])
    timeframe: str = "M15"
    confirm_timeframes: list[str] = field(default_factory=lambda: ["M15","H1"])

@dataclass
class EngineConfig:
    mode: TradingMode = TradingMode.PAPER
    initial_capital: float = 95.0
    risk: RiskConfig = field(default_factory=RiskConfig)
    instruments: list[InstrumentConfig] = field(default_factory=list)
    enabled_strategies: list[str] = field(default_factory=lambda: ["trend_following","ma_crossover","rsi_reversal","macd_confirmation","breakout","multi_timeframe","scalping"])
    scan_interval_sec: int = 15
    session_filter_enabled: bool = True
    ai_filter_enabled: bool = True
    min_signal_quality: float = 60.0
    commission_per_lot: float = 7.0
    slippage_points: float = 2.0
    # venue selection: mt5 | binance_spot | binance_futures | synthetic
    venue: str = os.getenv("VENUE", "mt5")
    binance_api_key: str = os.getenv("BINANCE_API_KEY", "")
    binance_api_secret: str = os.getenv("BINANCE_API_SECRET", "")
    binance_market: str = os.getenv("BINANCE_MARKET", "spot")          # spot | futures
    binance_testnet: bool = os.getenv("BINANCE_TESTNET", "false").lower() in ("1","true","yes")
    binance_quote: str = os.getenv("BINANCE_QUOTE", "USDT")
    binance_leverage: int = int(os.getenv("BINANCE_LEVERAGE", "1") or 1)
    mt5_path: str = os.getenv("MT5_PATH","")
    mt5_login: int = int(os.getenv("MT5_LOGIN","0") or 0)
    mt5_password: str = os.getenv("MT5_PASSWORD","")
    mt5_server: str = os.getenv("MT5_SERVER","")
    # scheduled-event blackout: path to the calendar the guard reads (see NEWS_GUARD.md)
    events_path: str = os.getenv("EVENTS_PATH", "config/events.json")

BINANCE_INSTRUMENTS = [
    InstrumentConfig("BTCUSDT","crypto",max_spread_points=2000,atr_multiplier_sl=2.0,atr_multiplier_tp=4.0,
                     min_atr_pct=0.0008,max_atr_pct=0.08,sessions=["sydney","tokyo","london","new_york"]),
    InstrumentConfig("ETHUSDT","crypto",max_spread_points=1500,atr_multiplier_sl=2.0,atr_multiplier_tp=4.0),
    InstrumentConfig("SOLUSDT","crypto",max_spread_points=1500),
    InstrumentConfig("BNBUSDT","crypto",max_spread_points=1500),
    InstrumentConfig("XRPUSDT","crypto",max_spread_points=2000),
    InstrumentConfig("ADAUSDT","crypto",max_spread_points=2000),
    InstrumentConfig("DOGEUSDT","crypto",max_spread_points=2500),
    InstrumentConfig("LINKUSDT","crypto",max_spread_points=2000),
]

DEFAULT_INSTRUMENTS = [
    InstrumentConfig("EURUSD","forex",max_spread_points=20),
    InstrumentConfig("GBPUSD","forex",max_spread_points=25),
    InstrumentConfig("USDJPY","forex",max_spread_points=25),
    InstrumentConfig("XAUUSD","metal",max_spread_points=35,atr_multiplier_sl=1.5,atr_multiplier_tp=3.0),
    InstrumentConfig("XAGUSD","metal",max_spread_points=40),
    InstrumentConfig("BTCUSD","crypto",max_spread_points=500,atr_multiplier_sl=2.0,atr_multiplier_tp=4.0),
    InstrumentConfig("ETHUSD","crypto",max_spread_points=300),
    InstrumentConfig("US30","index",max_spread_points=300),
    InstrumentConfig("NAS100","index",max_spread_points=300),
    InstrumentConfig("SPX500","index",max_spread_points=200),
]
