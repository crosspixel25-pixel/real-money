"""Resample 1h klines to 4h/1d without look-ahead (bar labelled by its open time)."""
from __future__ import annotations
import pandas as pd


def load(symbol: str, interval: str = "1h") -> pd.DataFrame:
    from pathlib import Path
    path = Path(__file__).parent / "data" / f"{symbol}_1h.csv.gz"
    df = pd.read_csv(path, parse_dates=["time"], index_col="time")
    if interval == "1h":
        return df
    rule = {"4h": "4h", "1d": "1D", "12h": "12h"}[interval]
    out = df.resample(rule, label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum", "trades": "sum"})
    return out.dropna()
