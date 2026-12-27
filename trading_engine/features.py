"""Causal feature engineering.

Every column here is computed from data at or before its own bar, and the signal-bar
features are only ever read *after* that bar has closed. That single rule is what makes the
backtest honest: no indicator may peek at the bar it is deciding on, and any channel
(Donchian, breakouts) is shifted by one bar so "the high of the last 24 bars" never includes
the current high.

Why these features (and so few of them):

* **ATR-based volatility** — stops and targets expressed in ATR units are scale-free across
  BTC at $30k and $100k, and they normalise risk to what the market is actually doing.
* **ADX + EMA separation** — the two cheapest, most stable proxies for "is there a trend".
  Used together they disagree often enough to keep the system out of chop.
* **Bollinger width rank + ATR rank** — regime *state* (compression vs expansion) rather than
  regime *direction*. Percentile ranks over a 168-hour window make them self-normalising.
* **Volume vs its own average** — breakout confirmation; a break with no participation fails.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def _rma(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high, low, close = df["high"], df["low"], df["close"]
    prev = close.shift(1)
    tr = pd.concat([(high - low), (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    return _rma(tr, n)


def adx(df: pd.DataFrame, n: int = 14) -> pd.Series:
    high, low = df["high"], df["low"]
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr = pd.concat([(high - low), (high - high.shift(1)).abs(), (low - low.shift(1)).abs()], axis=1).max(axis=1)
    atr_n = _rma(tr, n)
    plus_di = 100 * _rma(pd.Series(plus_dm, index=df.index), n) / atr_n
    minus_di = 100 * _rma(pd.Series(minus_dm, index=df.index), n) / atr_n
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return _rma(dx, n)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    delta = close.diff()
    gain = _rma(delta.clip(lower=0), n)
    loss = _rma(-delta.clip(upper=0), n)
    rs = gain / loss.replace(0, np.nan)
    return 100 - 100 / (1 + rs)


def rolling_rank(s: pd.Series, window: int) -> pd.Series:
    """Percentile rank (0..1) of the latest value inside its own trailing window."""
    return s.rolling(window, min_periods=max(20, window // 4)).apply(
        lambda x: float(np.mean(x[:-1] <= x[-1])), raw=True)


def build_features(df: pd.DataFrame, *, ema_fast: int = 20, ema_slow: int = 200,
                   atr_len: int = 14, vol_len: int = 20, donchian: int = 24,
                   rank_window: int = 168) -> pd.DataFrame:
    out = df.copy()
    c, h, l, v = out["close"], out["high"], out["low"], out["volume"]

    out["ema_fast"] = _ema(c, ema_fast)
    out["ema_slow"] = _ema(c, ema_slow)
    out["ema_slow_slope"] = out["ema_slow"].pct_change(24) * 1e4      # bps per day
    out["atr"] = atr(out, atr_len)
    out["atr_pct"] = out["atr"] / c * 100.0
    out["atr_rank"] = rolling_rank(out["atr_pct"], rank_window)
    out["atr_ma"] = out["atr"].rolling(vol_len, min_periods=vol_len).mean()

    mid = c.rolling(20, min_periods=20).mean()
    dev = c.rolling(20, min_periods=20).std(ddof=0)
    out["bb_mid"] = mid
    out["bb_up"] = mid + 2 * dev
    out["bb_lo"] = mid - 2 * dev
    out["bb_width"] = (out["bb_up"] - out["bb_lo"]) / mid
    out["bb_width_rank"] = rolling_rank(out["bb_width"], rank_window)

    out["adx"] = adx(out, 14)
    out["rsi"] = rsi(c, 14)
    out["vol_sma"] = v.rolling(vol_len, min_periods=vol_len).mean()
    out["vol_ratio"] = v / out["vol_sma"].replace(0, np.nan)

    # channels exclude the current bar — this is the look-ahead guard
    out["don_hi"] = h.rolling(donchian, min_periods=donchian).max().shift(1)
    out["don_lo"] = l.rolling(donchian, min_periods=donchian).min().shift(1)
    out["don_mid"] = (out["don_hi"] + out["don_lo"]) / 2

    out["ema_sep_atr"] = (out["ema_fast"] - out["ema_slow"]) / out["atr"].replace(0, np.nan)
    out["sma_20"] = mid
    return out
