"""Seven independently configurable strategies. Each returns at most one Signal per bar."""
from __future__ import annotations
from typing import Optional
from .base import Strategy
from ..models import Signal, Side


class TrendFollowingStrategy(Strategy):
    name="trend_following"; description="EMA stack + ADX trend continuation with RSI pullback guard"; min_bars=210
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        e9,e21,e50,e200=s["ema9"],s["ema21"],s["ema50"],s["ema200"]
        adx,rsi,close=s["adx"],s["rsi"],s["close"]
        if adx < 22: return None
        conf=[]
        if e9>e21>e50>e200 and close>e50:
            if rsi>78: return None
            conf=["EMA 9 > 21 > 50 > 200 (bullish stack)",f"ADX {adx:.1f} confirms trend strength",f"RSI {rsi:.1f} not overbought"]
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=min(95,55+adx/2),confluence=conf,
                reasons=["Higher-timeframe trend aligned upward","Pullback entry above EMA50"])
        if e9<e21<e50<e200 and close<e50:
            if rsi<22: return None
            conf=["EMA 9 < 21 < 50 < 200 (bearish stack)",f"ADX {adx:.1f} confirms trend strength",f"RSI {rsi:.1f} not oversold"]
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=min(95,55+adx/2),confluence=conf,
                reasons=["Higher-timeframe trend aligned downward","Pullback entry below EMA50"])
        return None


class MACrossoverStrategy(Strategy):
    name="ma_crossover"; description="EMA 9/21 crossover filtered by EMA200 regime"; min_bars=210
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        if s.get("ema9_prev") is None or s.get("ema21_prev") is None: return None
        crossed_up = s["ema9"]>s["ema21"] and s["ema9_prev"]<=s["ema21_prev"]
        crossed_dn = s["ema9"]<s["ema21"] and s["ema9_prev"]>=s["ema21_prev"]
        if crossed_up and s["close"]>s["ema200"]:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=65,
                confluence=["EMA9 crossed above EMA21","Price above EMA200 (regime filter)",f"MACD hist {s['macd_hist']:+.5f}"],
                reasons=["Fresh bullish crossover in an uptrend"])
        if crossed_dn and s["close"]<s["ema200"]:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=65,
                confluence=["EMA9 crossed below EMA21","Price below EMA200 (regime filter)",f"MACD hist {s['macd_hist']:+.5f}"],
                reasons=["Fresh bearish crossover in a downtrend"])
        return None


class RSIReversalStrategy(Strategy):
    name="rsi_reversal"; description="RSI exhaustion reversal at Bollinger extreme"; min_bars=60
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        rsi,close=s["rsi"],s["close"]
        if s["adx"]>40: return None   # do not fade a runaway trend
        if rsi<27 and close<=s["bb_lower"]*1.0005:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=58,
                confluence=[f"RSI {rsi:.1f} oversold","Price at/below lower Bollinger band","ADX < 40 (no runaway trend)"],
                reasons=["Mean-reversion long from statistical extreme"])
        if rsi>73 and close>=s["bb_upper"]*0.9995:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=58,
                confluence=[f"RSI {rsi:.1f} overbought","Price at/above upper Bollinger band","ADX < 40 (no runaway trend)"],
                reasons=["Mean-reversion short from statistical extreme"])
        return None


class MACDConfirmationStrategy(Strategy):
    name="macd_confirmation"; description="MACD histogram flip confirmed by EMA21 slope and RSI"; min_bars=60
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        hist,prev=s.get("macd_hist"),s.get("macd_hist_prev")
        if hist is None or prev is None: return None
        if hist>0 and prev<=0 and s["close"]>s["ema21"] and 45<s["rsi"]<75:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=62,
                confluence=["MACD histogram flipped positive","Price above EMA21",f"RSI {s['rsi']:.1f} in momentum zone"],
                reasons=["Momentum shift confirmed on MACD"])
        if hist<0 and prev>=0 and s["close"]<s["ema21"] and 25<s["rsi"]<55:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=62,
                confluence=["MACD histogram flipped negative","Price below EMA21",f"RSI {s['rsi']:.1f} in momentum zone"],
                reasons=["Momentum shift confirmed on MACD"])
        return None


class BreakoutStrategy(Strategy):
    name="breakout"; description="Donchian breakout with volatility expansion and ATR-scaled stops"; min_bars=60
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        if s.get("breakout_up") and s["close"]>s["ema50"] and s["atr"]>s["atr_avg20"]*1.05:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=67,
                confluence=[f"Close broke {s.get('breakout_lookback',20)}-bar high","Volatility expansion (ATR > 20-bar mean)","Price above EMA50"],
                reasons=["Range breakout with expanding volatility"])
        if s.get("breakout_down") and s["close"]<s["ema50"] and s["atr"]>s["atr_avg20"]*1.05:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=67,
                confluence=[f"Close broke {s.get('breakout_lookback',20)}-bar low","Volatility expansion (ATR > 20-bar mean)","Price below EMA50"],
                reasons=["Range breakdown with expanding volatility"])
        return None


class MultiTimeframeStrategy(Strategy):
    name="multi_timeframe"; description="Higher timeframe trend + lower timeframe trigger alignment"; min_bars=210
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        htf=s.get("htf")
        if not htf: return None
        if htf["ema50"]>htf["ema200"] and htf["close"]>htf["ema50"] and s["close"]>s["ema21"]>s["ema50"] and 50<s["rsi"]<72:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,quality=74,
                confluence=["HTF trend bullish (EMA50 > EMA200)","LTF EMA stack aligned","RSI in continuation zone"],
                reasons=["Multi-timeframe confluence long"])
        if htf["ema50"]<htf["ema200"] and htf["close"]<htf["ema50"] and s["close"]<s["ema21"]<s["ema50"] and 28<s["rsi"]<50:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,quality=74,
                confluence=["HTF trend bearish (EMA50 < EMA200)","LTF EMA stack aligned","RSI in continuation zone"],
                reasons=["Multi-timeframe confluence short"])
        return None


class ScalpingStrategy(Strategy):
    name="scalping"; description="Fast EMA/BB touch scalp with tight ATR stop; spread-sensitive"; min_bars=60
    def evaluate(self,symbol,s,info,cfg)->Optional[Signal]:
        # scalping requires tight spread relative to ATR
        if info.spread_cost_per_lot() <= 0: pass
        if s["atr"]<=0: return None
        spread_ratio = (info.spread_points*info.point)/s["atr"]
        if spread_ratio > 0.20: return None
        if s["rsi"]<32 and s["close"]<=s["bb_lower"] and s["ema9"]>s["ema9_prev2"]:
            return self.make_signal(symbol,Side.BUY,s,info,cfg,sl_mult=1.0,tp_mult=1.6,quality=52,
                confluence=["Fast EMA turning up","Lower Bollinger touch",f"Spread/ATR {spread_ratio:.1%} acceptable"],
                reasons=["Short-term scalp long"])
        if s["rsi"]>68 and s["close"]>=s["bb_upper"] and s["ema9"]<s["ema9_prev2"]:
            return self.make_signal(symbol,Side.SELL,s,info,cfg,sl_mult=1.0,tp_mult=1.6,quality=52,
                confluence=["Fast EMA turning down","Upper Bollinger touch",f"Spread/ATR {spread_ratio:.1%} acceptable"],
                reasons=["Short-term scalp short"])
        return None


REGISTRY = {c.name: c for c in [ScalpingStrategy, TrendFollowingStrategy, MACrossoverStrategy,
            RSIReversalStrategy, MACDConfirmationStrategy, BreakoutStrategy, MultiTimeframeStrategy]}

def build_strategies(enabled):
    return [REGISTRY[n]() for n in enabled if n in REGISTRY]
