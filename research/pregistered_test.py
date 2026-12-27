#!/usr/bin/env python3
"""Two candidates, fixed before looking at any result. No grid, no tuning.

P1 — risk-managed beta: equal weight across all available majors every month, scaled so the
     portfolio's trailing 30-day volatility hits 30% a year, never above 100% invested.
P2 — same, but only the top-2 names by 90-day momentum, inverse-vol weighted.

If P1 ≈ P2 then timing signals add nothing on daily crypto and the honest deliverable is the
risk layer, not an alpha claim. Same 5 OOS windows and the same sealed holdout as run_validation.
"""
import sys
from pathlib import Path
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trading_engine.portfolio_momentum import (AllocatorConfig, DEFAULT_UNIVERSE,
                                               backtest_allocator)

DATA = Path(__file__).parent / "data"
VOL_TARGET, COST = 0.30, 20.0


def panel():
    return pd.DataFrame({s: pd.read_csv(DATA / f"{s}_1d.csv.gz", parse_dates=["time"],
                                       index_col="time")["close"]
                         for s in DEFAULT_UNIVERSE}).sort_index()


def seg(c, a, b):
    return c[(c.index >= pd.Timestamp(a, tz="UTC")) & (c.index < pd.Timestamp(b, tz="UTC"))]


def run(kind: str, c: pd.DataFrame) -> dict:
    if kind == "P1":   # pure beta, no trend filter, no momentum ranking
        cfg = AllocatorConfig(top_k=8, momentum_days=90, weight_mode="equal",
                              use_trend_filter=False, vol_target_annual=VOL_TARGET,
                              cost_bps_round_trip=COST, entry_confirm=1, exit_confirm=1,
                              weight_band=0.02)
    else:              # P2: top-2 momentum, no SMA regime filter
        cfg = AllocatorConfig(top_k=2, momentum_days=90, weight_mode="inv_vol",
                              use_trend_filter=False, vol_target_annual=VOL_TARGET,
                              cost_bps_round_trip=COST, entry_confirm=1, exit_confirm=1,
                              weight_band=0.02)
    return backtest_allocator(c, cfg)


WINDOWS = [("2018-01-01", "2021-01-01", "2021-01-01", "2022-01-01"),
           ("2019-01-01", "2022-01-01", "2022-01-01", "2023-01-01"),
           ("2020-01-01", "2023-01-01", "2023-01-01", "2024-01-01"),
           ("2021-01-01", "2024-01-01", "2024-01-01", "2025-01-01"),
           ("2022-01-01", "2025-01-01", "2025-01-01", "2026-01-01")]


def main():
    c = panel()
    print("candidate                     CAGR%  Sharpe  maxDD%   vol%  expo%  drag%")
    for kind in ("P1", "P2"):
        m = run(kind, c)["metrics"]
        label = "P1 beta (all 8, vol-target)" if kind == "P1" else "P2 top-2 momentum 90d"
        print(f"{label:<28} {m['cagr_pct']:>5}  {m['sharpe']:>6}  {m['max_dd_pct']:>6} "
              f"{m['vol_pct']:>6} {m['avg_exposure_pct']:>5} {m['cost_drag_pct_total']:>6}")

    print("\nOut-of-sample year by year (never used for any choice):")
    hdr = f"{'OOS year':<22}" + "".join(f"{k:>22}" for k in ("P1", "P2", "BTC buy&hold"))
    print(hdr)
    equity = {"P1": [], "P2": []}
    for _, _, o0, o1 in WINDOWS:
        d = seg(c, o0, o1)
        cells = []
        for kind in ("P1", "P2"):
            r = run(kind, d); m = r["metrics"]
            cells.append(f"{m['sharpe']:>7.2f} sh {m['cagr_pct']:>6.0f}%")
            equity[kind].append(r["curve"]["equity"] / r["curve"]["equity"].iloc[0])
        b = d["BTCUSDT"]; bc = (b.iloc[-1] / b.iloc[0] - 1) * 100
        cells.append(f"{'':>7}    {bc:>6.0f}% b&h")
        print(f"{o0[:7]+'→'+o1[:7]:<22}" + "".join(f"{x:>22}" for x in cells))

    print("\nComposite across the 5 OOS years:")
    for kind in ("P1", "P2"):
        comp = pd.concat(equity[kind])
        tot = comp.iloc[-1] / comp.iloc[0] - 1
        dd = float(-(comp / comp.cummax() - 1).min()) * 100
        yr = np.mean([(e.iloc[-1] / e.iloc[0] - 1) for e in equity[kind]]) * 100
        print(f"  {kind}: total {tot*100:>7.1f}%  mean yearly {yr:>6.1f}%  maxDD {dd:>5.1f}%")

    print("\nSealed holdout 2023-2025 (train 2018-2022, nothing chosen on this data):")
    test = seg(c, "2023-01-01", "2026-01-01")
    for kind in ("P1", "P2"):
        m = run(kind, test)["metrics"]
        print(f"  {kind}: CAGR {m['cagr_pct']:>5}%  Sharpe {m['sharpe']:>5}  maxDD {m['max_dd_pct']:>5}%"
              f"  vol {m['vol_pct']}%  exposure {m['avg_exposure_pct']}%")
    b = test["BTCUSDT"]
    print(f"  BTC buy&hold: CAGR {((b.iloc[-1]/b.iloc[0])**(1/3)-1)*100:.0f}%  "
          f"maxDD {(b/b.cummax()-1).min()*-100:.0f}%")
    eq = (test / test.iloc[0]).mean(axis=1)
    print(f"  Equal-weight buy&hold (no risk control): CAGR {((eq.iloc[-1]/eq.iloc[0])**(1/3)-1)*100:.0f}%  "
          f"maxDD {(eq/eq.cummax()-1).min()*-100:.0f}%")


if __name__ == "__main__":
    main()
