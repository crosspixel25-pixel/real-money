"""Binance adapter tests. The exchange is a stateful fake (tests/fake_binance.py);
no network is used and no production path can substitute a fake."""
import os, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fake_binance import FakeBinanceExchange
from trading_engine.execution import BinanceBroker, BinanceClient, BinanceError, SymbolFilters
from trading_engine.models import Side


@pytest.fixture
def exchange():
    return FakeBinanceExchange(balances={"USDT": 95.0})


@pytest.fixture
def broker(exchange, tmp_path):
    b = BinanceBroker("key", "secret", market="spot", testnet=True,
                      transport=exchange, state_dir=str(tmp_path))
    assert b.connect()
    return b


# ---------------------------------------------------------------- signing / filters
def test_signature_is_hmac_sha256_of_query():
    import hashlib, hmac
    c = BinanceClient("k", "s")
    signed = c._sign({"symbol": "BTCUSDT", "timestamp": 1700000000000, "recvWindow": 5000})
    query, sig = signed.split("&signature=")
    expected = hmac.new(b"s", query.encode(), hashlib.sha256).hexdigest()
    assert sig == expected and query.startswith("symbol=BTCUSDT&timestamp=")


def test_symbol_filters_parse_and_round():
    raw = {"symbol": "BTCUSDT", "baseAsset": "BTC", "quoteAsset": "USDT",
           "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.01"},
                       {"filterType": "LOT_SIZE", "stepSize": "0.00001", "minQty": "0.00001", "maxQty": "9000"},
                       {"filterType": "NOTIONAL", "minNotional": "5.0"}]}
    f = SymbolFilters.from_exchange_info(raw)
    assert f.tick_size == 0.01 and f.step_size == 0.00001 and f.min_notional == 5.0 and f.digits == 2
    assert f.round_qty(0.000479) == pytest.approx(0.00047)   # never rounds up past the step
    assert f.round_qty(1.23456789) == pytest.approx(1.23456)


# ---------------------------------------------------------------- connection / metadata
def test_connect_loads_filters_and_venue_capabilities(broker):
    assert broker.connected
    assert broker.symbols() == ["BTCUSDT"]
    assert broker.supports_short is False          # spot cannot short
    info = broker.symbol_info("BTCUSDT")
    assert info.min_notional == 5.0 and info.volume_step == 0.00001
    assert info.asset_class == "crypto"


def test_tick_and_klines_shape(broker):
    t = broker.tick("BTCUSDT")
    assert t["bid"] == 96000.0 and t["ask"] == 96001.0
    df = broker.rates("BTCUSDT", "M15", 60)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert len(df) == 60 and str(df.index.tz) is not None


def test_account_reports_real_balances(broker):
    a = broker.account()
    assert a.balance == pytest.approx(95.0) and a.currency == "USDT" and a.mode == "demo"


# ---------------------------------------------------------------- trading lifecycle
def test_market_buy_creates_protected_position(broker, exchange):
    res = broker.market_order("BTCUSDT", Side.BUY, 0.0005, 95000.0, 97500.0, comment="trend_following")
    assert res.ok and res.volume == 0.0005
    positions = broker.positions()
    assert len(positions) == 1
    p = positions[0]
    assert p.side is Side.BUY and p.stop_loss == 95000.0 and p.take_profit == 97500.0
    assert len(exchange.oco) == 2, "an OCO (TP + SL) must be armed immediately after entry"
    assert any("order/oco" in c[1] for c in exchange.calls)


def test_short_is_rejected_on_spot(broker):
    res = broker.market_order("BTCUSDT", Side.SELL, 0.0005, 0, 0)
    assert not res.ok and "spot" in res.message.lower()


def test_quantity_below_minimum_is_rejected(broker):
    res = broker.market_order("BTCUSDT", Side.BUY, 0.000001, 95000, 97000)
    assert not res.ok and "below exchange minimum" in res.message


def test_close_position_realises_pnl_from_fills(broker, exchange):
    entry = broker.market_order("BTCUSDT", Side.BUY, 0.0005, 95000.0, 97500.0).price
    ticket = broker.positions()[0].ticket
    res = broker.close_position(ticket)
    assert res.ok
    assert broker.positions() == []
    closed = broker.closed_trades()
    assert len(closed) == 1
    trade = closed[0]
    assert trade["symbol"] == "BTCUSDT" and trade["reason"] == "manual_close"
    # buy at ask 96001, sell at bid 96000 -> small loss incl. commissions, never a fabricated gain
    assert trade["profit"] < 0
    assert "exchange trade fills" in trade["pnl_source"]
    assert exchange.balances["BTC"] == pytest.approx(0.0, abs=1e-12)


def test_protection_failure_flattens_position(tmp_path):
    """If the OCO cannot be placed the adapter must flatten immediately - no naked position."""
    ex = FakeBinanceExchange(balances={"USDT": 95.0}, fail_oco="insufficient balance")
    b = BinanceBroker("key", "secret", testnet=True, transport=ex, state_dir=str(tmp_path))
    assert b.connect()
    res = b.market_order("BTCUSDT", Side.BUY, 0.0005, 95000, 97500)
    assert res.ok, "the entry itself succeeds"
    assert b.positions() == [], "an unprotected position must never be left open"
    closed = b.closed_trades()
    assert closed and closed[0]["reason"] == "closed_unprotected"
    assert any("side=SELL" in (c[2] or "") for c in ex.calls), "a market sell must have been sent"


def test_state_persists_across_reconnect(exchange, tmp_path):
    b1 = BinanceBroker("key", "secret", testnet=True, transport=exchange, state_dir=str(tmp_path))
    b1.connect()
    b1.market_order("BTCUSDT", Side.BUY, 0.0005, 95000, 97500)
    b2 = BinanceBroker("key", "secret", testnet=True, transport=exchange, state_dir=str(tmp_path))
    b2.connect()
    assert len(b2.positions()) == 1, "open positions must survive a process restart"


def test_exchange_side_exit_is_reconciled(broker, exchange):
    """If the OCO fills on the exchange, the engine must notice the position is gone."""
    broker.market_order("BTCUSDT", Side.BUY, 0.0005, 95000, 97500)
    exchange.balances["BTC"] = 0.0          # TP/SL executed on Binance
    broker.positions()
    assert broker.positions() == []
    assert broker.closed_trades()[0]["reason"] == "exchange_exit"


def test_diagnose_reports_permissions(broker, exchange):
    report = broker.diagnose()
    assert report["ok"] and report["venue"] == "Binance Spot"
    assert report["withdrawal_permission"] is False
    assert any(c["check"] == "account read" and c["ok"] for c in report["checks"])


def test_error_hints_are_actionable():
    from trading_engine.execution.binance_broker import _diagnose_hint
    assert "restricted" in _diagnose_hint(BinanceError(451, 451, "restricted location"))
    assert "whitelist" in _diagnose_hint(BinanceError(401, -2015, "Invalid API-key"))
    assert "NTP" in _diagnose_hint(BinanceError(400, -1021, "timestamp"))


def test_futures_capabilities_without_network():
    """Futures venue advertises shorting; order routing differs but construction is offline-safe."""
    b = BinanceBroker("key", "secret", market="futures", testnet=True,
                      transport=FakeBinanceExchange(), state_dir="/tmp/bn_fut")
    assert b.supports_short is True
    assert b.name == "Binance Futures"
