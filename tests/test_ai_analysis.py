import pytest
from trading_engine.ai_analysis import AIAnalyzer
from trading_engine.config import InstrumentConfig
from trading_engine.models import Side, Signal, SymbolInfo
from trading_engine.technical_analysis.snapshot import prepare, snapshot_at
from conftest import make_trend_df

INFO = SymbolInfo(symbol="EURUSD", digits=5, point=0.00001, tick_size=0.00001, tick_value=1.0,
                  contract_size=100000, spread_points=10, bid=1.0999, ask=1.1001)


def snap_for(df, i=-1):
    return snapshot_at(prepare(df), len(df) + i if i < 0 else i)


def make_signal(side=Side.BUY, quality=70, entry=1.10, sl=1.0985, tp=1.103):
    return Signal(symbol="EURUSD", side=side, strategy="test", timeframe="M15", entry=entry,
                  stop_loss=sl, take_profit=tp, quality=quality,
                  confluence=["EMA stack", "MACD positive", "RSI momentum"],
                  reasons=["unit test"])


def test_rejects_unusual_volatility():
    snap = clean_snapshot()
    snap["atr"] = snap["close"] * 0.2   # 20% ATR => far above max band
    a = AIAnalyzer().assess(make_signal(), snap, INFO, InstrumentConfig("EURUSD"))
    assert not a.accepted and a.volatility_regime == "unusual"


def test_rejects_conflicting_long():
    snap = clean_snapshot(ema9=1.0985, ema21=1.0990, ema50=1.0995, ema200=1.1010,
                          macd_hist=-0.0002, rsi=78.0)
    a = AIAnalyzer(min_quality=40).assess(make_signal(Side.BUY), snap, INFO, InstrumentConfig("EURUSD"))
    assert not a.accepted
    assert a.conflicts, "conflicts must be explained"


def clean_snapshot(**over):
    snap = {"close": 1.1000, "open": 1.0995, "high": 1.1005, "low": 1.0992,
            "ema9": 1.0998, "ema21": 1.0995, "ema50": 1.0990, "ema200": 1.0980,
            "rsi": 62.0, "macd_hist": 0.00012, "adx": 28.0, "atr": 0.00080,
            "bb_upper": 1.1015, "bb_lower": 1.0985, "bar_time": "2025-01-01T10:00:00+00:00"}
    snap.update(over)
    return snap


def test_accepts_clean_aligned_setup():
    a = AIAnalyzer(min_quality=40).assess(make_signal(Side.BUY), clean_snapshot(), INFO, InstrumentConfig("EURUSD"))
    assert a.accepted, a.explanation
    assert a.quality > 40 and a.explanation
    assert a.volatility_regime == "normal"


def test_ai_never_returns_volume_or_prices():
    a = AIAnalyzer().assess(make_signal(), clean_snapshot(), INFO, InstrumentConfig("EURUSD"))
    d = a.to_dict()
    assert not any(k in d for k in ("volume", "entry", "stop_loss", "take_profit"))


def test_rank_orders_by_quality():
    sigs = [make_signal(quality=q) for q in (40, 90, 65)]
    ranked = AIAnalyzer.rank(sigs)
    assert [s.quality for s in ranked] == [90, 65, 40]
