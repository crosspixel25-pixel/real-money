"""Technical indicators - pure pandas/numpy (no TA-Lib required).
All functions take a DataFrame with columns: open,high,low,close,volume
and return Series/dict aligned to input. No look-ahead: values at row i use only data <= i.
"""
from __future__ import annotations
import numpy as np, pandas as pd

def _s(x): return pd.Series(x) if not isinstance(x,pd.Series) else x

def ema(close, period:int):
    return _s(close).ewm(span=period, adjust=False).mean()

def sma(close, period:int):
    return _s(close).rolling(period).mean()

def rsi(close, period:int=14):
    """Wilder's RSI. Boundary cases are defined rather than masked:
    no losses at all → 100, no gains at all → 0, not a single change → neutral 50."""
    d=_s(close).diff(); gain=d.clip(lower=0); loss=-d.clip(upper=0)
    avg_gain=gain.ewm(alpha=1/period, adjust=False).mean(); avg_loss=loss.ewm(alpha=1/period, adjust=False).mean()
    rs=avg_gain/avg_loss.replace(0,np.nan)
    out=100-(100/(1+rs))
    out=out.mask((avg_loss==0)&(avg_gain>0), 100.0)     # only up bars: maximum strength
    out=out.mask((avg_loss==0)&(avg_gain==0), 50.0)     # completely flat: no information
    out=out.mask((avg_gain==0)&(avg_loss>0), 0.0)
    return out.fillna(50.0)

def macd(close, fast=12, slow=26, signal=9):
    ef=ema(close,fast); es=ema(close,slow); line=ef-es; sig=ema(line,signal)
    return {"macd":line,"signal":sig,"histogram":line-sig}

def bollinger(close, period=20, std=2.0):
    mid=sma(close,period); sd=_s(close).rolling(period).std()
    return {"middle":mid,"upper":mid+std*sd,"lower":mid-std*sd,"width":(mid+std*sd)-(mid-std*sd),"pct_b":(_s(close)-(mid-std*sd))/((mid+std*sd)-(mid-std*sd)).replace(0,np.nan)}

def atr(df, period=14):
    h,l,c=df["high"],df["low"],df["close"]; pc=c.shift(1)
    tr=pd.concat([h-l,(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, adjust=False).mean()

def adx(df, period=14):
    h,l,c=df["high"],df["low"],df["close"]
    up=h.diff(); down=-l.diff()
    plus_dm=np.where((up>down)&(up>0),up,0.0); minus_dm=np.where((down>up)&(down>0),down,0.0)
    pc=c.shift(1); tr=pd.concat([h-l,(h-pc).abs(),(l-pc).abs()],axis=1).max(axis=1)
    atr_s=tr.ewm(alpha=1/period,adjust=False).mean()
    plus_di=100*pd.Series(plus_dm,index=df.index).ewm(alpha=1/period,adjust=False).mean()/atr_s.replace(0,np.nan)
    minus_di=100*pd.Series(minus_dm,index=df.index).ewm(alpha=1/period,adjust=False).mean()/atr_s.replace(0,np.nan)
    dx=100*(plus_di-minus_di).abs()/(plus_di+minus_di).replace(0,np.nan)
    return dx.ewm(alpha=1/period,adjust=False).mean().fillna(0)

def support_resistance(df, lookback=50):
    h=df["high"].tail(lookback); l=df["low"].tail(lookback)
    return {"resistance":float(h.max()),"support":float(l.min()),"range":float(h.max()-l.min())}

def breakout(df, lookback=20):
    if len(df)<lookback+1: return {"breakout_up":False,"breakout_down":False}
    prev_high=df["high"].iloc[-lookback-1:-1].max(); prev_low=df["low"].iloc[-lookback-1:-1].min()
    last=df.iloc[-1]
    return {"breakout_up":bool(last["close"]>prev_high),"breakout_down":bool(last["close"]<prev_low),"prev_high":float(prev_high),"prev_low":float(prev_low)}

def candlestick_patterns(df):
    """Returns dict of booleans for last candle."""
    if len(df)<2: return {}
    o,h,l,c=df["open"].iloc[-1],df["high"].iloc[-1],df["low"].iloc[-1],df["close"].iloc[-1]
    body=abs(c-o); rng=h-l if h!=l else 1e-12; upper=h-max(o,c); lower=min(o,c)-l
    return {
        "doji": bool(body < 0.1*rng),
        "hammer": bool(lower>2*body and upper<0.3*body and c>o),
        "shooting_star": bool(upper>2*body and lower<0.3*body and c<o),
        "bullish_engulfing": bool(c>o and df["close"].iloc[-2]<df["open"].iloc[-2] and c>df["open"].iloc[-2] and o<df["close"].iloc[-2]),
        "bearish_engulfing": bool(c<o and df["close"].iloc[-2]>df["open"].iloc[-2] and c<df["open"].iloc[-2] and o>df["close"].iloc[-2]),
        "body":float(body),"range":float(rng),
    }

def compute_all(df):
    c=df["close"]
    m=macd(c); b=bollinger(c)
    return {
        "ema9":float(ema(c,9).iloc[-1]),"ema21":float(ema(c,21).iloc[-1]),
        "ema50":float(ema(c,50).iloc[-1]) if len(df)>=50 else float(ema(c,50).iloc[-1]),
        "ema200":float(ema(c,200).iloc[-1]) if len(df)>=10 else float(c.iloc[-1]),
        "rsi":float(rsi(c).iloc[-1]),"macd":float(m["macd"].iloc[-1]),"macd_signal":float(m["signal"].iloc[-1]),"macd_hist":float(m["histogram"].iloc[-1]),
        "bb_upper":float(b["upper"].iloc[-1]),"bb_middle":float(b["middle"].iloc[-1]),"bb_lower":float(b["lower"].iloc[-1]),"bb_pct_b":float(b["pct_b"].iloc[-1]) if pd.notna(b["pct_b"].iloc[-1]) else 0.5,
        "atr":float(atr(df).iloc[-1]),"adx":float(adx(df).iloc[-1]),
        **support_resistance(df),**breakout(df),**candlestick_patterns(df),
        "close":float(c.iloc[-1]),
    }


# ─────────────── added for the advanced analysis panel ───────────────
def stochastic(df, k_period: int = 14, d_period: int = 3):
    """%K = where the close sits inside the recent high-low range, 0-100. %D is its 3-bar average."""
    h, l, c = df["high"], df["low"], df["close"]
    hh = h.rolling(k_period).max(); ll = l.rolling(k_period).min()
    k = 100 * (c - ll) / (hh - ll).replace(0, np.nan)
    return {"k": k.fillna(50.0), "d": k.rolling(d_period).mean()}


def ichimoku(df, tenkan: int = 9, kijun: int = 26, senkou: int = 52):
    """Ichimoku Kinko Hyo, the parts that are not displaced into the future.

    • tenkan (conversion) — midpoint of the last 9 bars' range
    • kijun (base) — midpoint of the last 26
    • senkou A/B — the cloud, plotted 26 bars *ahead*; we return the raw values and say so, because
      showing a cloud at the current bar (as many simplified implementations do) is look-ahead.
    • chikou — close shifted 26 bars back; also future-referencing, returned as raw values only.
    """
    h, l, c = df["high"], df["low"], df["close"]
    mid = lambda n: (h.rolling(n).max() + l.rolling(n).min()) / 2
    tenkan_s, kijun_s = mid(tenkan), mid(kijun)
    senkou_a = ((tenkan_s + kijun_s) / 2).shift(kijun)
    senkou_b = mid(senkou).shift(kijun)
    state = {
        "tenkan": float(tenkan_s.iloc[-1]) if len(df) else None,
        "kijun": float(kijun_s.iloc[-1]) if len(df) else None,
        "cloud_a": float(senkou_a.iloc[-1]) if len(df) else None,
        "cloud_b": float(senkou_b.iloc[-1]) if len(df) else None,
        "note": "cloud values are the levels projected onto this bar from 26 bars ago — not a forward forecast",
    }
    if state["tenkan"] is not None and state["kijun"] is not None:
        state["tenkan_above_kijun"] = state["tenkan"] > state["kijun"]
    price = float(c.iloc[-1]) if len(df) else None
    if price is not None and state["cloud_a"] is not None and state["cloud_b"] is not None:
        top, bottom = max(state["cloud_a"], state["cloud_b"]), min(state["cloud_a"], state["cloud_b"])
        state["price_vs_cloud"] = "above" if price > top else "below" if price < bottom else "inside"
    return {"tenkan": tenkan_s, "kijun": kijun_s, "senkou_a": senkou_a, "senkou_b": senkou_b, "state": state}


def fibonacci(df, lookback: int = 100, ratios=(0.236, 0.382, 0.5, 0.618, 0.786)):
    """Retracement levels between the highest high and lowest low of the lookback window.

    These are proportions of a range, not physics. The value is that thousands of traders watch the
    same five numbers, so orders cluster there — which is a statement about crowding, not about magic.
    """
    window = df.tail(lookback)
    hi, lo = float(window["high"].max()), float(window["low"].min())
    up = float(window["close"].iloc[-1]) >= float(window["close"].iloc[0])
    span = hi - lo
    levels = {}
    for r in ratios:
        price = hi - span * r if up else lo + span * r
        levels[f"{r:.3f}"] = round(price, 8)
    return {"high": round(hi, 8), "low": round(lo, 8), "direction": "up-leg" if up else "down-leg",
            "levels": levels, "lookback_bars": int(min(lookback, len(df)))}


def vwap(df, anchor_period: int | None = None):
    """Volume-weighted average price. With `anchor_period` it resets every N bars, otherwise it is
    cumulative from the start of the frame (a running session VWAP)."""
    typical = (df["high"] + df["low"] + df["close"]) / 3
    vol = df["volume"].replace(0, np.nan).fillna(1.0)
    pv = (typical * vol)
    if anchor_period:
        group = np.arange(len(df)) // int(anchor_period)
        return pv.groupby(group).cumsum() / vol.groupby(group).cumsum()
    return pv.cumsum() / vol.cumsum()


def obv(df):
    """On-balance volume: running total of volume, added on up bars and subtracted on down bars."""
    direction = np.sign(df["close"].diff().fillna(0.0))
    return (direction * df["volume"]).cumsum()
