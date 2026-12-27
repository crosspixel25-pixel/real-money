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
    d=_s(close).diff(); gain=d.clip(lower=0); loss=-d.clip(upper=0)
    avg_gain=gain.ewm(alpha=1/period, adjust=False).mean(); avg_loss=loss.ewm(alpha=1/period, adjust=False).mean()
    rs=avg_gain/avg_loss.replace(0,np.nan); out=100-(100/(1+rs)); return out.fillna(50.0)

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
