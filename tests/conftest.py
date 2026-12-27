import os, sys
import numpy as np, pandas as pd, pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ENV", "test")


def make_trend_df(n=400, start=1.0800, slope=0.00004, noise=0.00012, seed=3, freq="15min"):
    rng = np.random.default_rng(seed)
    close = start + np.cumsum(rng.normal(slope, noise, n))
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) + np.abs(rng.normal(0, noise * 0.6, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, noise * 0.6, n))
    idx = pd.date_range("2025-01-01", periods=n, freq=freq, tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.integers(50, 500, n)}, index=idx)


@pytest.fixture
def trend_df(): return make_trend_df()


@pytest.fixture
def downtrend_df(): return make_trend_df(slope=-0.00004, seed=11)


def make_wavy_trend_df(n=600, slope=0.00003, wave=0.0025, period=24, noise=0.00012, seed=4):
    """Trend with repeating pullbacks - the realistic pattern trend strategies look for."""
    rng = np.random.default_rng(seed)
    i = np.arange(n)
    close = 1.0800 + slope * i + wave * np.sin(i / period) + rng.normal(0, noise, n)
    open_ = np.concatenate([[close[0]], close[:-1]])
    high = np.maximum(open_, close) + np.abs(rng.normal(0, noise * 0.5, n))
    low = np.minimum(open_, close) - np.abs(rng.normal(0, noise * 0.5, n))
    idx = pd.date_range("2025-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close,
                         "volume": rng.integers(50, 500, n)}, index=idx)


@pytest.fixture
def wavy_uptrend(): return make_wavy_trend_df()


@pytest.fixture
def wavy_downtrend(): return make_wavy_trend_df(slope=-0.00003, seed=13)


@pytest.fixture
def flat_df():
    n = 300
    close = np.full(n, 1.1000)
    idx = pd.date_range("2025-01-01", periods=n, freq="15min", tz="UTC")
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close,
                         "volume": 100}, index=idx)
