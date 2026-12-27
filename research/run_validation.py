#!/usr/bin/env python3
"""Validation harness — the numbers in research/RESULTS.md come from here.

Three independent tests, run once and reported whatever they say:

A. **Walk-forward analysis** of the core allocator.
   IS 3 years / OOS 1 year / step 1 year. A 3×3 grid (top_k × momentum lookback) is optimised
   on each IS window by Sharpe, then applied unchanged to the next OOS year. Walk-forward
   efficiency = mean OOS Sharpe ÷ mean IS Sharpe. Above ~0.5 means the parameters generalise;
   below ~0.2 means the IS result was noise.

B. **Cost sensitivity** — the same configuration at 10 / 20 / 35 bps round trip. A system that
   only works at the cheapest assumption is not tradable.

C. **Sealed holdout** — 2023-2025 was never used to choose anything. Both systems are measured
   on it, once.
"""
from __future__ import annotations
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trading_engine.portfolio_momentum import (AllocatorConfig, DEFAULT_UNIVERSE,
                                               backtest_allocator)
from trading_engine.backtest_v2 import BacktestConfig, run_backtest
from trading_engine.costs import CostModel
from trading_engine.risk_engine import RiskPolicy
from trading_engine.strategies_v2 import STRATEGY_BREAKOUT, STRATEGY_RANGE, STRATEGY_TREND
from research.resample import load

DATA = Path(__file__).parent / "data"
GRID = [(k, m) for k in (1, 2, 3) for m in (60, 90, 120)]


def panel() -> pd.DataFrame:
    closes = {}
    for sym in DEFAULT_UNIVERSE:
        f = DATA / f"{sym}_1d.csv.gz"
        if not f.exists():
            continue
        closes[sym] = pd.read_csv(f, parse_dates=["time"], index_col="time")["close"]
    return pd.DataFrame(closes).sort_index()


def sharpe_of(res: dict) -> float:
    return float(res["metrics"]["sharpe"])


def segment(close: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    m = (close.index >= pd.Timestamp(start, tz="UTC")) & (close.index < pd.Timestamp(end, tz="UTC"))
    return close[m]


def walk_forward(close: pd.DataFrame, cost_bps: float = 20.0) -> dict:
    windows = [("2018-01-01", "2021-01-01", "2021-01-01", "2022-01-01"),
               ("2019-01-01", "2022-01-01", "2022-01-01", "2023-01-01"),
               ("2020-01-01", "2023-01-01", "2023-01-01", "2024-01-01"),
               ("2021-01-01", "2024-01-01", "2024-01-01", "2025-01-01"),
               ("2022-01-01", "2025-01-01", "2025-01-01", "2026-01-01")]
    rows, oos_curves = [], []
    for is0, is1, oos0, oos1 in windows:
        is_data, oos_data = segment(close, is0, is1), segment(close, oos0, oos1)
        if len(is_data) < 300 or len(oos_data) < 120:
            continue
        best, best_cfg = None, None
        for k, mom in GRID:
            cfg = AllocatorConfig(top_k=k, momentum_days=mom, cost_bps_round_trip=cost_bps)
            r = backtest_allocator(is_data, cfg)
            s = sharpe_of(r)
            if best is None or s > best:
                best, best_cfg = s, cfg
        oos = backtest_allocator(oos_data, best_cfg)
        rows.append({"IS window": f"{is0[:7]}→{is1[:7]}", "OOS": f"{oos0[:7]}→{oos1[:7]}",
                     "chosen": best_cfg.hash(), "IS sharpe": round(best, 2),
                     "OOS sharpe": round(sharpe_of(oos), 2),
                     "OOS CAGR%": oos["metrics"]["cagr_pct"],
                     "OOS maxDD%": oos["metrics"]["max_dd_pct"]})
        oos_curves.append(oos["curve"]["equity"] / oos["curve"]["equity"].iloc[0])
    df = pd.DataFrame(rows)
    is_mean = df["IS sharpe"].mean()
    oos_mean = df["OOS sharpe"].mean()
    composite = pd.concat(oos_curves)
    comp_ret = composite.iloc[-1] / composite.iloc[0] - 1
    comp_dd = float(-(composite / composite.cummax() - 1).min())
    return {"table": df, "wfe": oos_mean / is_mean if is_mean else 0.0,
            "is_mean": is_mean, "oos_mean": oos_mean,
            "pct_positive_windows": float((df["OOS sharpe"] > 0).mean() * 100),
            "composite_return_pct": float(comp_ret * 100),
            "composite_max_dd_pct": comp_dd * 100}


def cost_sensitivity(close: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, bps in (("tight", 10.0), ("typical", 20.0), ("stressed", 35.0)):
        r = backtest_allocator(close, AllocatorConfig(cost_bps_round_trip=bps))
        m = r["metrics"]
        rows.append({"cost": f"{name} ({bps:.0f} bps)", "CAGR%": m["cagr_pct"], "Sharpe": m["sharpe"],
                     "maxDD%": m["max_dd_pct"], "cost drag%": m["cost_drag_pct_total"]})
    return pd.DataFrame(rows)


def holdout_core(close: pd.DataFrame) -> dict:
    """Train 2018-2022 (choose the grid point), test 2023-2025 exactly once."""
    train, test = segment(close, "2018-01-01", "2023-01-01"), segment(close, "2023-01-01", "2026-01-01")
    best, best_cfg = None, None
    for k, mom in GRID:
        cfg = AllocatorConfig(top_k=k, momentum_days=mom)
        s = sharpe_of(backtest_allocator(train, cfg))
        if best is None or s > best:
            best, best_cfg = s, cfg
    res = backtest_allocator(test, best_cfg)
    btc = test["BTCUSDT"]
    bench = {"btc_cagr_pct": round(((btc.iloc[-1] / btc.iloc[0]) ** (1 / 3) - 1) * 100, 1),
             "btc_max_dd_pct": round(float(-(btc / btc.cummax() - 1).min()) * 100, 1)}
    eqw = (test / test.iloc[0]).mean(axis=1)
    bench["equal_weight_cagr_pct"] = round(((eqw.iloc[-1] / eqw.iloc[0]) ** (1 / 3) - 1) * 100, 1)
    bench["equal_weight_max_dd_pct"] = round(float(-(eqw / eqw.cummax() - 1).min()) * 100, 1)
    return {"chosen": best_cfg.hash(), "is_sharpe": round(best, 2), "metrics": res["metrics"],
            "benchmark": bench}


def holdout_intraday(cost_bps: float = 20.0) -> pd.DataFrame:
    rows = []
    for interval in ("1h", "4h"):
        for sym in DEFAULT_UNIVERSE[:3]:
            df = load(sym, interval)
            test = df[df.index >= pd.Timestamp("2024-01-01", tz="UTC")]
            cfg = BacktestConfig(initial_equity=1000.0,
                                 cost=CostModel.from_preset("typical"),
                                 policy=RiskPolicy(risk_per_trade_pct=0.5),
                                 research_mode=True)
            m = run_backtest(test, sym, cfg)["metrics"]
            rows.append({"tf": interval, "symbol": sym.replace("USDT", ""), "trades": m["trades"],
                         "exp_R": round(m["expectancy_r"], 3), "win%": round(m["win_rate"], 1),
                         "net_R": round(m["net_r"], 1), "maxDD%": round(m["max_drawdown_pct"], 1),
                         "p(no edge)": round(m["p_value"], 3)})
    return pd.DataFrame(rows)


def main() -> int:
    close = panel()
    print(f"universe: {list(close.columns)}  {close.index[0].date()} → {close.index[-1].date()}\n")

    print("=== A. WALK-FORWARD (core allocator, 20 bps) ===")
    wf = walk_forward(close)
    print(wf["table"].to_string(index=False))
    print(f"\nWFE = {wf['wfe']:.2f}   IS mean Sharpe {wf['is_mean']:.2f} → OOS mean {wf['oos_mean']:.2f}")
    print(f"OOS windows profitable: {wf['pct_positive_windows']:.0f}%   "
          f"composite OOS return {wf['composite_return_pct']:.1f}%  "
          f"composite maxDD {wf['composite_max_dd_pct']:.1f}%")

    print("\n=== B. COST SENSITIVITY (core, full history, default config) ===")
    print(cost_sensitivity(close).to_string(index=False))

    print("\n=== C1. SEALED HOLDOUT 2023-2025 — core allocator ===")
    hc = holdout_core(close)
    print(f"chosen on train: {hc['chosen']} (IS Sharpe {hc['is_sharpe']})")
    print("OOS metrics:", {k: v for k, v in hc["metrics"].items()})
    print("benchmarks :", hc["benchmark"])

    print("\n=== C2. SEALED HOLDOUT 2024-2025 — intraday archetypes (should be rejected) ===")
    print(holdout_intraday().to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
