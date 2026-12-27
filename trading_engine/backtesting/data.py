"""Historical data acquisition for backtests (MT5 when available, CSV otherwise)."""
from __future__ import annotations
import os
import pandas as pd

def load_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.lower() for c in df.columns]
    for col in ("open", "high", "low", "close"):
        if col not in df.columns: raise ValueError(f"CSV missing column {col}")
    if "time" in df.columns: df = df.set_index(pd.to_datetime(df["time"]))
    elif "date" in df.columns: df = df.set_index(pd.to_datetime(df["date"]))
    return df

def load_mt5(symbol: str, timeframe: str, bars: int = 20000):
    from ..execution.mt5_broker import MT5Broker, MT5_AVAILABLE, BrokerUnavailable
    if not MT5_AVAILABLE: raise BrokerUnavailable("MetaTrader5 not available on this host")
    b = MT5Broker(mt5_login=int(os.getenv("MT5_LOGIN", "0") or 0), password=os.getenv("MT5_PASSWORD", ""),
                  server=os.getenv("MT5_SERVER", ""), path=os.getenv("MT5_PATH", ""))
    if not b.connect(): raise BrokerUnavailable("cannot connect to MT5 for historical data")
    df = b.rates(symbol, timeframe, bars)
    b.shutdown()
    if df is None: raise BrokerUnavailable(f"no rates returned for {symbol} {timeframe}")
    return df

def synth_history(symbol: str, timeframe: str, bars: int = 3000) -> pd.DataFrame:
    """Deterministic synthetic history - for engine smoke tests only, never labelled as live data."""
    from ..execution.offline_feed import OfflineFeed
    return OfflineFeed(symbols=[symbol]).rates(symbol, timeframe, bars)
