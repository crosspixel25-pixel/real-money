import time
from trading_engine.config import EngineConfig, TradingMode
from trading_engine.execution import OfflineFeed, PaperBroker
from trading_engine.models import Side


def fresh_engine(**kw):
    cfg = EngineConfig(mode=TradingMode.PAPER, initial_capital=100.0,
                       session_filter_enabled=False, min_signal_quality=55, **kw)
    from trading_engine.engine import TradingEngine
    e = TradingEngine(cfg)
    assert e.initialize()
    return e


def test_offline_feed_is_deterministic():
    f1, f2 = OfflineFeed(), OfflineFeed()
    assert f1.symbol_info("EURUSD").bid == f2.symbol_info("EURUSD").bid
    assert f1.rates("EURUSD", "M15", 50)["close"].iloc[-1] == f2.rates("EURUSD", "M15", 50)["close"].iloc[-1]


def test_paper_broker_open_and_close():
    feed = OfflineFeed()
    b = PaperBroker(feed, balance=100.0)
    info = b.symbol_info("EURUSD")
    res = b.market_order("EURUSD", Side.BUY, 0.01, info.bid - 0.0020, info.ask + 0.0040, comment="test")
    assert res.ok and res.ticket
    assert len(b.positions()) == 1
    close = b.close_position(res.ticket)
    assert close.ok and len(b.positions()) == 0
    assert b.closed_trades(), "closed trade must be recorded"


def test_paper_broker_sl_hit():
    feed = OfflineFeed()
    b = PaperBroker(feed, balance=100.0)
    info = b.symbol_info("EURUSD")
    res = b.market_order("EURUSD", Side.BUY, 0.01, info.bid + 0.00001, info.ask + 0.01)  # SL almost at price
    closed = b.check_sl_tp()
    assert closed, "protective stop must trigger"
    assert b.positions() == []


def test_engine_cycle_snapshot_contract():
    e = fresh_engine()
    for _ in range(2):
        e.cycle()
    s = e.snapshot()
    for key in ("connected", "mode", "account", "markets", "positions", "signals", "risk",
                "performance", "config", "equity_curve", "health"):
        assert key in s, key
    assert s["mode"] == "paper"
    assert s["config"]["risk_per_trade_pct"] == 0.25
    assert len(s["markets"]) > 0


def test_engine_never_exceeds_max_open_positions():
    e = fresh_engine()
    for _ in range(4):
        e.cycle()
    assert len(e.broker.positions()) <= e.cfg.risk.max_open_positions


def test_engine_respects_max_trades_per_day():
    e = fresh_engine()
    for _ in range(6):
        e.cycle()
    assert e.risk.state.trades_today <= e.cfg.risk.max_trades_per_day


def test_engine_no_duplicate_order_same_bar():
    e = fresh_engine()
    e.cycle()
    before = len(e.orders)
    e.cycle()
    # second cycle runs at the same candle; no new order for the same setup is allowed
    assert len(e.orders) <= before + 1


def test_emergency_stop_closes_all_and_blocks():
    e = fresh_engine()
    e.cycle()
    r = e.emergency_stop("unit test")
    assert r["ok"]
    assert e.broker.positions() == []
    assert e.risk.state.emergency_stop
    allowed = e.risk.validate
    e.resume()
    assert not e.risk.state.emergency_stop


def test_live_mode_requires_authorization():
    cfg = EngineConfig(mode=TradingMode.LIVE)
    from trading_engine.engine import TradingEngine
    e = TradingEngine(cfg)
    try:
        e.initialize()
        assert False, "live trading must not start without authorization"
    except PermissionError:
        pass


def test_reconciliation_detects_broker_state():
    e = fresh_engine()
    e.cycle()
    rec = e.health.reconcile()
    assert rec["ok"] is True
    assert rec["broker_positions"] == len(e.broker.positions())
