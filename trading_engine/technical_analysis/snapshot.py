"""Builds causal indicator snapshots shared by live scanning and backtesting.

Every value at index i is computed from bars <= i only (vectorised but strictly causal),
which removes look-ahead bias from both live signals and backtests.
"""
from __future__ import annotations
import numpy as np, pandas as pd
from ..indicators import ema, rsi, macd, bollinger, atr, adx

REQUIRED_COLS = ["open","high","low","close"]

def prepare(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    c = out["close"]
    out["ema9"]=ema(c,9); out["ema21"]=ema(c,21); out["ema50"]=ema(c,50); out["ema200"]=ema(c,200)
    m=macd(c); out["macd"]=m["macd"]; out["macd_sig"]=m["signal"]; out["macd_hist"]=m["histogram"]
    b=bollinger(c); out["bb_up"]=b["upper"]; out["bb_mid"]=b["middle"]; out["bb_low"]=b["lower"]; out["bb_b"]=b["pct_b"]
    out["rsi"]=rsi(c); out["atr"]=atr(out); out["adx"]=adx(out)
    out["atr_avg20"]=out["atr"].rolling(20).mean()
    out["hh20"]=out["high"].rolling(20).max().shift(1)
    out["ll20"]=out["low"].rolling(20).min().shift(1)
    out["ema9_prev"]=out["ema9"].shift(1); out["ema21_prev"]=out["ema21"].shift(1)
    out["macd_hist_prev"]=out["macd_hist"].shift(1); out["ema9_prev2"]=out["ema9"].shift(2)
    return out

def snapshot_at(df: pd.DataFrame, i: int, htf: pd.DataFrame|None=None, htf_i: int|None=None) -> dict:
    """Extract a strategy-ready dict for bar i. Only rows <= i are read."""
    r = df.iloc[i]
    s = {
        "close": float(r["close"]), "open": float(r["open"]), "high": float(r["high"]), "low": float(r["low"]),
        "volume": float(r.get("tick_volume", r.get("volume", 0)) or 0),
        "ema9": float(r["ema9"]), "ema21": float(r["ema21"]), "ema50": float(r["ema50"]), "ema200": float(r["ema200"]),
        "ema9_prev": _f(r["ema9_prev"]), "ema21_prev": _f(r["ema21_prev"]), "ema9_prev2": _f(r["ema9_prev2"]),
        "rsi": float(r["rsi"]), "macd": float(r["macd"]), "macd_signal": float(r["macd_sig"]),
        "macd_hist": float(r["macd_hist"]), "macd_hist_prev": _f(r["macd_hist_prev"]),
        "bb_upper": float(r["bb_up"]), "bb_middle": float(r["bb_mid"]), "bb_lower": float(r["bb_low"]),
        "bb_pct_b": _f(r["bb_b"], 0.5),
        "atr": float(r["atr"]), "atr_avg20": _f(r["atr_avg20"], float(r["atr"])), "adx": float(r["adx"]),
        "breakout_up": bool(pd.notna(r["hh20"]) and r["close"] > r["hh20"]),
        "breakout_down": bool(pd.notna(r["ll20"]) and r["close"] < r["ll20"]),
        "prev_high": _f(r["hh20"]), "prev_low": _f(r["ll20"]), "breakout_lookback": 20,
        "bar_index": int(i), "bar_time": str(r.name),
    }
    if htf is not None and htf_i is not None:
        h = htf.iloc[htf_i]
        s["htf"] = {"close": float(h["close"]), "ema50": float(h["ema50"]), "ema200": float(h["ema200"]),
                    "rsi": float(h["rsi"]), "adx": float(h["adx"])}
    return s

def _f(v, default=None):
    try:
        if pd.isna(v): return default
    except Exception: pass
    return float(v)
