"""End-to-end engine test on the Binance venue using the fake exchange transport.

Proves the full venue path: instrument discovery -> crypto instrument config ->
strategy signals -> AI filter -> risk sizing against Binance filters -> order ->
position management, and that a spot venue refuses short signals.
"""
import os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fake_binance import FakeBinanceExchange
from trading_engine.config import BINANCE_INSTRUMENTS, EngineConfig, TradingMode
from trading_engine.engine import TradingEngine
from trading_engine.execution import BinanceBroker, PaperBroker
from trading_engine.models import Side, Signal, SignalStatus


def make_engine(tmp_path, session_filter=False, risk_pct=0.25):
    ex = FakeBinanceExchange(balances={"USDT": 95.0})
    bn = BinanceBroker("key", "secret", market="spot", testnet=True, transport=ex, state_dir=str(tmp_path))
    cfg = EngineConfig(mode=TradingMode.PAPER, initial_capital=95.0, session_filter_enabled=session_filter,
                       min_signal_quality=50, risk=None, instruments=list(BINANCE_INSTRUMENTS)) if False else \
          EngineConfig(mode=TradingMode.PAPER, initial_capital=95.0, session_filter_enabled=session_filter,
                       min_signal_quality=50, instruments=list(BINANCE_INSTRUMENTS))
    broker = PaperBroker(bn, balance=95.0, commission_per_lot=0.0)
    eng = TradingEngine(cfg, broker=broker)
    assert eng.initialize()
    return eng, ex


def test_engine_discovers_only_broker_symbols(tmp_path):
    eng, _ = make_engine(tmp_path)
    assert [c.symbol for c in eng.instruments.enabled()] == ["BTCUSDT"]
    info = eng._info("BTCUSDT")
    assert info.min_notional == 5.0 and info.asset_class == "crypto"


def test_crypto_trades_outside_forex_sessions(tmp_path):
    """Crypto is 24/7: the session filter must never block it."""
    eng, _ = make_engine(tmp_path, session_filter=True)
    rows = eng.scanner.scan()
    assert rows and rows[0]["symbol"] == "BTCUSDT"


def test_spot_venue_rejects_short_signals(tmp_path):
    eng, _ = make_engine(tmp_path)
    sig = Signal(symbol="BTCUSDT", side=Side.SELL, strategy="test", timeframe="M15",
                 entry=96000, stop_loss=96800, take_profit=94400, quality=70,
                 confluence=["test"], reasons=["test"])
    snap = {"close": 96000, "atr": 300, "rsi": 60, "ema9": 95900, "ema21": 95800,
            "ema50": 95700, "ema200": 95000, "macd_hist": 1.0}
    assert eng._process_signal(sig, snap, eng.instruments.get("BTCUSDT")) is False
    assert sig.status is SignalStatus.REJECTED
    assert "long-only" in sig.rejection_reason


def test_engine_cycles_and_respects_limits(tmp_path):
    eng, ex = make_engine(tmp_path)
    for _ in range(3):
        eng.cycle()
    snap = eng.snapshot()
    assert snap["mode"] == "paper"
    assert snap["config"]["instruments"][0]["asset_class"] == "crypto"
    assert len(snap["positions"]) <= eng.cfg.risk.max_open_positions
    assert eng.risk.state.trades_today <= eng.cfg.risk.max_trades_per_day
    # any fill must be a long: spot cannot short
    for p in snap["positions"]:
        assert p["side"] == "BUY"


def test_min_notional_guard_can_skip_everything(tmp_path):
    """With a $5 minimum notional and a 0.24 risk budget the bot must skip, not oversize."""
    eng, _ = make_engine(tmp_path)
    info = eng._info("BTCUSDT")
    from trading_engine.models import AccountState
    from trading_engine.risk_management import RiskManager
    from trading_engine.config import RiskConfig
    rm = RiskManager(RiskConfig(risk_per_trade_pct=0.25))
    sig = Signal(symbol="BTCUSDT", side=Side.BUY, strategy="t", timeframe="M15",
                 entry=96000, stop_loss=96050, take_profit=96100, quality=70)  # very tight stop
    d = rm.position_size(AccountState(balance=95, equity=95, free_margin=95, leverage=1), info, sig)
    assert not d.allowed
    assert "notional" in d.reason or "margin" in d.reason


def test_buy_signal_produces_sized_order(tmp_path):
    """A clean long signal must reach execution with risk-correct sizing on Binance filters."""
    eng, ex = make_engine(tmp_path)
    cfg = eng.instruments.get("BTCUSDT")
    sig = Signal(symbol="BTCUSDT", side=Side.BUY, strategy="trend_following", timeframe="M15",
                 entry=96000.0, stop_loss=95000.0, take_profit=98000.0, quality=80,
                 confluence=["EMA stack bullish", "ADX 31 trending", "RSI 58 continuation"],
                 reasons=["unit test"])
    snap = {"close": 96000.0, "atr": 210.0, "rsi": 58.0, "adx": 31.0,
            "ema9": 95950.0, "ema21": 95880.0, "ema50": 95700.0, "ema200": 95000.0,
            "macd_hist": 12.0, "bb_upper": 96400.0, "bb_lower": 95500.0,
            "spread_points": 100.0, "bar_time": "2026-01-01T00:00:00+00:00"}
    assert eng._process_signal(sig, snap, cfg) is True, sig.rejection_reason
    assert sig.volume > 0
    budget = 95.0 * eng.cfg.risk.risk_per_trade_pct / 100.0
    assert sig.risk_amount <= budget + 1e-9, "risk must never exceed the configured budget"
    positions = eng.broker.positions()
    assert len(positions) == 1 and positions[0].side is Side.BUY
    assert positions[0].stop_loss > 0, "every venue must carry a stop-loss"
