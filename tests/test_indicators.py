import numpy as np, pandas as pd
from trading_engine.indicators import rsi, ema, atr, adx, bollinger, macd, candlestick_patterns
from trading_engine.technical_analysis.snapshot import prepare, snapshot_at
from conftest import make_trend_df


def test_rsi_bounds(trend_df):
    r = rsi(trend_df["close"])
    assert r.dropna().between(0, 100).all()
    assert r.iloc[-1] > 50, "rising series should give RSI > 50"


def test_ema_converges_to_price_on_flat(flat_df):
    e = ema(flat_df["close"], 20)
    assert abs(e.iloc[-1] - flat_df["close"].iloc[-1]) < 1e-4


def test_atr_positive(trend_df):
    a = atr(trend_df)
    assert (a.dropna() > 0).all()


def test_adx_bounds(trend_df):
    a = adx(trend_df)
    assert a.dropna().between(0, 100).all()


def test_bollinger_ordering(trend_df):
    b = bollinger(trend_df["close"])
    valid = b["upper"].dropna().index
    assert (b["upper"].loc[valid] >= b["middle"].loc[valid]).all()
    assert (b["middle"].loc[valid] >= b["lower"].loc[valid]).all()


def test_macd_components(trend_df):
    m = macd(trend_df["close"])
    assert np.allclose((m["macd"] - m["signal"]).dropna(), m["histogram"].dropna())


def test_candlestick_pattern_detection():
    idx = pd.date_range("2025-01-01", periods=2, freq="15min", tz="UTC")
    df = pd.DataFrame({"open": [1.0, 0.99], "high": [1.01, 1.02], "low": [0.99, 0.98], "close": [0.995, 1.015],
                       "volume": [1, 1]}, index=idx)
    pats = candlestick_patterns(df)
    assert pats["bullish_engulfing"] is True


def test_snapshot_is_causal():
    """A snapshot computed on a prefix must equal the same row in the full-frame computation."""
    df = make_trend_df(300)
    full = prepare(df)
    i = 250
    prefix = prepare(df.iloc[: i + 1])
    a = snapshot_at(full, i)
    b = snapshot_at(prefix, i)
    for key in ("ema200", "rsi", "atr", "adx", "macd_hist", "bb_upper", "close"):
        assert abs(a[key] - b[key]) < 1e-12, key
