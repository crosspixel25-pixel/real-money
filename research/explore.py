#!/usr/bin/env python3
"""Archetype / timeframe comparison on the TRAIN period only.

The 2024-2025 holdout is not touched here. Anything that survives this screen is tested once,
afterwards, with the parameters frozen.
"""
from __future__ import annotations
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trading_engine.backtest_v2 import BacktestConfig, run_backtest
from trading_engine.costs import CostModel
from trading_engine.risk_engine import RiskPolicy
from trading_engine.strategies_v2 import STRATEGY_BREAKOUT, STRATEGY_RANGE, STRATEGY_TREND
from research.resample import load

TRAIN_END = "2024-01-01"

SUBSETS = {
    "trend": (STRATEGY_TREND,),
    "breakout": (STRATEGY_BREAKOUT,),
    "range": (STRATEGY_RANGE,),
    "all": None,
}

def main() -> int:
    rows = []
    for interval in ("1h", "4h", "1d"):
        for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            df = load(symbol, interval)
            train = df[df.index < TRAIN_END]
            for name, subset in SUBSETS.items():
                cfg = BacktestConfig(
                    initial_equity=1000.0,
                    cost=CostModel.from_preset("typical"),
                    policy=RiskPolicy(risk_per_trade_pct=0.5, max_leverage=1.0),
                    research_mode=True, strategy_subset=subset,
                )
                res = run_backtest(train, symbol, cfg)
                m = res["metrics"]
                rows.append({"tf": interval, "symbol": symbol.replace("USDT", ""), "set": name,
                             "trades": m["trades"], "win%": round(m["win_rate"], 1),
                             "exp_R": round(m["expectancy_r"], 3), "PF": round(min(m["profit_factor"], 99), 2),
                             "SQN": round(m["sqn"], 2), "maxDD%": round(m["max_drawdown_pct"], 1),
                             "R": round(m["net_r"], 1), "p": round(m["p_value"], 3)})
    out = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print("\n=== TRAIN 2021-01 → 2023-12, 20 bps round-trip cost, 0.5% risk ===")
    print(out.to_string(index=False))
    print("\nAggregate by timeframe and archetype (sum R, weighted expectancy):")
    agg = out.groupby(["tf", "set"]).apply(
        lambda g: pd.Series({"trades": g.trades.sum(),
                             "net_R": g.R.sum(),
                             "exp_R": round((g.exp_R * g.trades).sum() / max(g.trades.sum(), 1), 3),
                             "avg_win%": round(g["win%"].mean(), 1)}), include_groups=False)
    print(agg.to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
