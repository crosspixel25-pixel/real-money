#!/usr/bin/env python3
"""Download real hourly klines from Binance's public archive (data.binance.vision).

The live API is geo-blocked in many regions; the monthly archive is not. Each month is a
small zip with 1-minute-to-1-day candles, so this gives honest, survivorship-free data for
research and walk-forward validation.

    python3 research/download_binance_data.py --symbols BTCUSDT ETHUSDT SOLUSDT \
        --interval 1h --start 2021-01 --end 2025-12
"""
from __future__ import annotations
import argparse, io, zipfile, sys, time
from datetime import date
from pathlib import Path

import pandas as pd
import requests

BASE = "https://data.binance.vision/data/spot/monthly/klines"
COLS = ["open_time", "open", "high", "low", "close", "volume", "close_time",
        "quote_volume", "trades", "taker_base", "taker_quote", "ignore"]
OUT = Path(__file__).parent / "data"


def months(start: str, end: str):
    y0, m0 = map(int, start.split("-"))
    y1, m1 = map(int, end.split("-"))
    y, m = y0, m0
    while (y, m) <= (y1, m1):
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def fetch_month(symbol: str, interval: str, y: int, m: int, session) -> pd.DataFrame | None:
    name = f"{symbol}-{interval}-{y}-{m:02d}"
    for url in (f"{BASE}/{symbol}/{interval}/{name}.zip", f"{BASE}/{symbol}/{interval}/{name}.zip"):
        try:
            r = session.get(url, timeout=45)
        except requests.RequestException:
            continue
        if r.status_code != 200:
            continue
        try:
            z = zipfile.ZipFile(io.BytesIO(r.content))
        except zipfile.BadZipFile:
            continue
        csv = z.read(z.namelist()[0]).decode()
        df = pd.read_csv(io.StringIO(csv), header=None if not csv.startswith("open_time") else 0)
        if "open_time" not in df.columns:
            df.columns = COLS[: len(df.columns)]
        return df
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT", "SOLUSDT"])
    ap.add_argument("--interval", default="1h")
    ap.add_argument("--start", default="2021-01")
    ap.add_argument("--end", default="2025-12")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    s = requests.Session()
    s.headers["User-Agent"] = "bomeki-research/1.0"
    for symbol in args.symbols:
        frames, missing = [], []
        for y, m in months(args.start, args.end):
            df = fetch_month(symbol, args.interval, y, m, s)
            if df is None:
                missing.append(f"{y}-{m:02d}")
                continue
            frames.append(df)
            time.sleep(0.05)
        if not frames:
            print(f"{symbol}: no data", file=sys.stderr)
            continue
        out = pd.concat(frames, ignore_index=True)
        ot = pd.to_numeric(out["open_time"], errors="coerce")
        ot = ot.where(ot < 10**14, ot / 1000)          # some months are stamped in microseconds
        out["time"] = pd.to_datetime(ot, unit="ms", utc=True, errors="coerce")
        out = out.dropna(subset=["time"])
        keep = ["time", "open", "high", "low", "close", "volume", "trades"]
        out = out[keep].astype({c: "float64" for c in keep[1:-1]})
        out["trades"] = pd.to_numeric(out["trades"], errors="coerce").fillna(0).astype("int64")
        out = out.drop_duplicates(subset="time").sort_values("time").reset_index(drop=True)
        path = OUT / f"{symbol}_{args.interval}.csv.gz"
        out.to_csv(path, index=False, compression="gzip")
        span = f"{out.time.iloc[0]} → {out.time.iloc[-1]}"
        print(f"{symbol}: {len(out):,} bars  {span}  missing={missing or 'none'}  -> {path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
