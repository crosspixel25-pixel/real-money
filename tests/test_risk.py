import pytest
from datetime import datetime, timezone
from trading_engine.config import RiskConfig
from trading_engine.models import AccountState, Position, Side, Signal, SymbolInfo
from trading_engine.risk_management import RiskManager


def sig(side=Side.BUY, entry=1.1000, sl=1.0980, tp=1.1040, symbol="EURUSD"):
    return Signal(symbol=symbol, side=side, strategy="test", timeframe="M15", entry=entry,
                  stop_loss=sl, take_profit=tp)


def info(**kw):
    base = dict(symbol="EURUSD", digits=5, point=0.00001, tick_size=0.00001, tick_value=1.0,
                contract_size=100000, volume_min=0.01, volume_max=100, volume_step=0.01,
                spread_points=10.0, bid=1.09995, ask=1.10005)
    base.update(kw)
    return SymbolInfo(**base)


def acct(equity=1000.0, free=1000.0, leverage=500):
    return AccountState(balance=equity, equity=equity, free_margin=free, leverage=leverage, peak_equity=equity)


def test_volume_respects_risk_budget():
    rm = RiskManager(RiskConfig(risk_per_trade_pct=0.25))
    d = rm.position_size(acct(1000), info(), sig())
    # budget 2.50 USD, SL 20 pips => 200 USD risk per lot => 0.0125 -> floored to 0.01 lots
    assert d.allowed
    assert abs(d.volume - 0.01) < 1e-9
    assert d.risk_amount <= 2.50 + 1e-9


def test_skips_when_min_volume_exceeds_budget():
    rm = RiskManager(RiskConfig(risk_per_trade_pct=0.25))
    d = rm.position_size(acct(100), info(), sig())
    assert not d.allowed
    assert "min broker volume" in d.reason
    assert d.volume == 0.0


def test_never_exceeds_risk_to_meet_min_lot():
    rm = RiskManager(RiskConfig(risk_per_trade_pct=2.0))  # generous 2% budget = 2.00 USD
    d = rm.position_size(acct(100), info(volume_min=0.01), sig())
    assert d.allowed and d.risk_amount <= 2.0 + 1e-9
    # one tick less budget and the trade must be skipped, never upsized
    rm2 = RiskManager(RiskConfig(risk_per_trade_pct=1.0))
    d2 = rm2.position_size(acct(100), info(volume_min=0.01), sig())
    assert not d2.allowed and d2.volume == 0.0


def test_risk_reward_rejection():
    rm = RiskManager(RiskConfig(min_risk_reward=2.0))
    d = rm.validate(sig(tp=1.1020), acct(), info(), [])   # 1:1
    assert not d.allowed and "risk/reward" in d.reason


def test_stop_loss_mandatory():
    rm = RiskManager(RiskConfig())
    s = sig(); s.stop_loss = 0
    d = rm.validate(s, acct(), info(), [])
    assert not d.allowed


def test_sl_tp_ordering_validated():
    rm = RiskManager(RiskConfig())
    d = rm.validate(sig(side=Side.BUY, sl=1.1040, tp=1.0980), acct(), info(), [])
    assert not d.allowed and "ordering" in d.reason


def test_max_open_positions():
    rm = RiskManager(RiskConfig(max_open_positions=1))
    pos = Position(ticket=1, symbol="GBPUSD", side=Side.BUY, volume=0.01, entry_price=1.26,
                   stop_loss=1.25, take_profit=1.28, open_time="2025-01-01T00:00:00+00:00")
    d = rm.validate(sig(), acct(), info(), [pos])
    assert not d.allowed and "max open positions" in d.reason


def test_duplicate_symbol_blocked():
    rm = RiskManager(RiskConfig(max_open_positions=5))
    pos = Position(ticket=1, symbol="EURUSD", side=Side.BUY, volume=0.01, entry_price=1.10,
                   stop_loss=1.09, take_profit=1.12, open_time="2025-01-01T00:00:00+00:00")
    d = rm.validate(sig(), acct(), info(), [pos])
    assert not d.allowed and "already open" in d.reason


def test_daily_loss_lock():
    rm = RiskManager(RiskConfig(max_daily_loss_pct=1.0))
    a = acct(1000)
    rm.roll_day(1000)
    rm.state.day_start_equity = 1000
    a.equity = 989  # -1.1%
    d = rm.validate(sig(), a, info(), [])
    assert not d.allowed and "DAILY LOSS LOCK" in d.reason


def test_drawdown_lock():
    rm = RiskManager(RiskConfig(max_drawdown_pct=5.0))
    rm.state.peak_equity = 1000
    a = acct(940)
    d = rm.validate(sig(), a, info(), [])
    assert not d.allowed and "DRAWDOWN LOCK" in d.reason


def test_emergency_stop_blocks_everything():
    rm = RiskManager(RiskConfig())
    rm.emergency_stop("test")
    d = rm.validate(sig(), acct(), info(), [])
    assert not d.allowed and "emergency" in d.reason.lower()
    rm.resume()
    assert rm.validate(sig(), acct(), info(), []).allowed


def test_spread_limit():
    rm = RiskManager(RiskConfig())
    d = rm.validate(sig(), acct(), info(spread_points=45), [], max_spread_points=30)
    assert not d.allowed and "spread" in d.reason


def test_max_trades_per_day():
    rm = RiskManager(RiskConfig(max_trades_per_day=1))
    rm.register_trade()
    d = rm.validate(sig(), acct(), info(), [])
    assert not d.allowed and "max trades per day" in d.reason
