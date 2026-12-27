"""The CORE strategy, exposed to the app — allocation, orders, and the evidence behind it.

This module is the single source of truth that the API and the UI read from. It deliberately
carries **the measured evidence** for every strategy family next to the logic, so the interface
cannot quietly claim more than the research supports: if a number changes here, the copy in the
dashboard changes with it.

Three things it does
--------------------
1. ``latest_allocation()`` — what the core system would hold right now, per asset, with the
   reason for each decision written in plain English.
2. ``plan_orders()`` — how to get from the current book to that target, including the cost
   estimate and the venue-minimum refusal (never raise risk to clear a minimum).
3. ``evidence()`` — the frozen research results, including the *failed* research, so the UI can
   show both.

Data source: the daily close panel bundled in ``research/data`` (Binance archive, 2018-01 →
2025-12-31). When the app runs somewhere that can reach Binance or MT5, pass a fresher panel to
``latest_allocation`` and everything else works unchanged. The response always states the date of
the data it used, so a stale snapshot can never be mistaken for a live quote.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .portfolio_momentum import (DEFAULT_UNIVERSE, AllocatorConfig, backtest_allocator,
                                 build_panel, scale_to_vol_target, target_weights)

DATA_DIR = Path(__file__).resolve().parents[1] / "research" / "data"

#: The configuration that survived validation. Frozen — changing a number here invalidates the
#: walk-forward results in research/RESULTS.md and must be re-validated before it ships.
CORE_CONFIG = AllocatorConfig(
    momentum_days=90,
    momentum_fast_days=30,
    slow_blend=0.7,
    trend_sma=200,
    top_k=2,
    max_weight=0.50,
    weight_mode="inv_vol",
    use_trend_filter=True,
    vol_target_annual=0.30,
    entry_confirm=2,
    exit_confirm=2,
    rebalance_days=28,
    weight_band=0.05,
    cost_bps_round_trip=20.0,
)

#: Minimum order size in USDT. Below this the exchange rejects the order; the system skips the
#: trade instead of increasing size to fit (raising risk to satisfy a venue rule is forbidden).
MIN_NOTIONAL_USD = 5.0


@lru_cache(maxsize=4)
def load_panel(universe: tuple[str, ...] = DEFAULT_UNIVERSE) -> pd.DataFrame:
    """Daily closes for the majors that have data, indexed by UTC date."""
    series = {}
    for sym in universe:
        f = DATA_DIR / f"{sym}_1d.csv.gz"
        if not f.exists():
            continue
        s = pd.read_csv(f, parse_dates=["time"], index_col="time")["close"]
        if s.index.tz is None:
            s.index = s.index.tz_localize("UTC")
        series[sym] = s
    if not series:
        raise FileNotFoundError(f"no daily data under {DATA_DIR}; run research/download_binance_data.py")
    return pd.DataFrame(series).sort_index()


def _plain_reason(sym: str, row: pd.Series, held: bool, cfg: AllocatorConfig) -> str:
    """One sentence a beginner can act on, for one asset, on one day."""
    price, sma = float(row["close"]), float(row["sma"]) if pd.notna(row["sma"]) else float("nan")
    slow = float(row["ret_slow"]) if pd.notna(row["ret_slow"]) else float("nan")
    trend_ok = pd.notna(sma) and price > sma
    momentum_ok = pd.notna(slow) and slow > 0
    if pd.isna(sma) or pd.isna(slow):
        return f"{sym}: not enough history yet to judge the trend."
    parts = []
    parts.append(f"price {'above' if trend_ok else 'below'} its {cfg.trend_sma}-day average "
                 f"({(price / sma - 1) * 100:+.1f}%)")
    parts.append(f"{cfg.momentum_days}-day return {slow * 100:+.1f}%")
    verdict = "both trend checks pass" if (trend_ok and momentum_ok) else "at least one trend check fails"
    tail = "so it stays eligible" if held else "so it is not eligible to buy"
    return f"{sym}: {', '.join(parts)} — {verdict}, {tail}."


def latest_allocation(as_of: str | pd.Timestamp | None = None,
                      panel: pd.DataFrame | None = None,
                      cfg: AllocatorConfig = CORE_CONFIG) -> dict:
    """Target portfolio for the most recent decision date at or before ``as_of``."""
    close = panel if panel is not None else load_panel()
    if as_of is not None:
        close = close[close.index <= pd.Timestamp(as_of, tz="UTC")]
    if len(close) < cfg.trend_sma + 5:
        raise ValueError(f"need at least {cfg.trend_sma + 5} daily bars to evaluate the core system")

    date = close.index[-1]
    feat = build_panel(close, cfg)
    raw = target_weights(feat, date, cfg)
    held = set(raw)
    weights, scale = scale_to_vol_target(close, raw, cfg.vol_target_annual, cfg.vol_min_exposure)

    rows = []
    for sym, f in feat.items():
        if date not in f.index:
            continue
        r = f.loc[date]
        if pd.isna(r["close"]):
            continue
        eligible = bool(r["eligible"]) if not pd.isna(r["eligible"]) else False
        rows.append({
            "symbol": sym,
            "price": round(float(r["close"]), 6),
            "weight_pct": round(float(weights.get(sym, 0.0)) * 100, 2),
            "in_target": bool(float(weights.get(sym, 0.0)) > 1e-6),
            "eligible": eligible,
            "passes_trend": bool(pd.notna(r["sma"]) and float(r["close"]) > float(r["sma"])),
            "ret_90d_pct": None if pd.isna(r["ret_slow"]) else round(float(r["ret_slow"]) * 100, 1),
            "ret_30d_pct": None if pd.isna(r["ret_fast"]) else round(float(r["ret_fast"]) * 100, 1),
            "momentum_score": None if pd.isna(r["ret_slow"]) else round(
                float(cfg.slow_blend * r["ret_slow"] + (1 - cfg.slow_blend) * r["ret_fast"]), 4),
            "vol_annual_pct": None if pd.isna(r["vol"]) else round(float(r["vol"]) * (365 ** 0.5) * 100, 1),
            "reason": _plain_reason(sym, r, sym in held, cfg),
        })
    rows.sort(key=lambda d: (-d["weight_pct"], -(d["momentum_score"] or -9)))

    invested = sum(w["weight_pct"] for w in rows)
    return {
        "strategy": "core",
        "name": "Core — trend + momentum allocator",
        "as_of": date.strftime("%Y-%m-%d"),
        "data_source": "Binance daily archive (bundled), 2018-01-01 → present in dataset",
        "data_note": ("Historical snapshot: this is the last available daily bar, not a live quote. "
                      "Connect a live feed to evaluate today."),
        "config": {"top_k": cfg.top_k, "momentum_days": cfg.momentum_days,
                   "trend_sma": cfg.trend_sma, "vol_target_annual_pct": cfg.vol_target_annual * 100,
                   "rebalance_days": cfg.rebalance_days, "cost_bps_round_trip": cfg.cost_bps_round_trip},
        "invested_pct": round(invested, 2),
        "cash_pct": round(100.0 - invested, 2),
        "vol_scale": round(scale, 3),
        "vol_scale_note": ("Exposure was scaled down to keep expected volatility near the target. "
                           "1.0 means the raw allocation was already within target."),
        "positions": rows,
        "next_rebalance": "first decision window after the last bar; the system decides monthly, not daily",
        "orders_needed": "see /api/strategy/core/orders",
    }


def plan_orders(equity: float, current_weights: dict[str, float],
                allocation: dict, prices: dict[str, float] | None = None,
                min_notional: float = MIN_NOTIONAL_USD,
                cost_bps_round_trip: float = 20.0) -> dict:
    """Deltas from the current book to the target, with the venue-minimum refusal applied."""
    target = {p["symbol"]: p["weight_pct"] / 100.0 for p in allocation["positions"] if p["in_target"]}
    symbols = set(target) | {s for s, w in current_weights.items() if abs(w) > 1e-9}
    orders, skipped = [], []
    for sym in sorted(symbols):
        price = (prices or {}).get(sym) or next(
            (p["price"] for p in allocation["positions"] if p["symbol"] == sym), None)
        if not price:
            skipped.append({"symbol": sym, "reason": "no price available — cannot size the order"})
            continue
        now = float(current_weights.get(sym, 0.0))
        want = float(target.get(sym, 0.0))
        delta_w = want - now
        notional = abs(delta_w) * equity
        if notional < 1e-6:
            continue
        if notional < min_notional:
            skipped.append({"symbol": sym, "notional_usd": round(notional, 2),
                            "reason": (f"order would be ${notional:.2f}, below the ${min_notional:.0f} "
                                       "venue minimum — skipped rather than increasing risk")})
            continue
        orders.append({"symbol": sym, "side": "BUY" if delta_w > 0 else "SELL",
                       "weight_from_pct": round(now * 100, 2), "weight_to_pct": round(want * 100, 2),
                       "notional_usd": round(notional, 2), "qty": round(notional / price, 8),
                       "price": price, "est_cost_usd": round(notional * cost_bps_round_trip / 1e4 / 2, 2)})
    est = sum(o["est_cost_usd"] for o in orders)
    return {"equity_usd": round(equity, 2), "orders": orders, "skipped": skipped,
            "est_cost_usd": round(est, 2),
            "est_cost_pct_equity": round(est / equity * 100, 3) if equity else 0.0}


@lru_cache(maxsize=2)
def _curve_json(start: str, cost_bps: float) -> tuple[dict, ...]:
    close = load_panel()
    close = close[close.index >= pd.Timestamp(start, tz="UTC")]
    cfg = AllocatorConfig(**{**CORE_CONFIG.__dict__, "cost_bps_round_trip": cost_bps})
    res = backtest_allocator(close, cfg)
    curve = res["curve"]
    step = max(1, len(curve) // 400)
    pts = curve.iloc[::step]
    return tuple({"date": d.strftime("%Y-%m-%d"), "equity": round(float(e), 4),
                  "exposure_pct": round(float(x) * 100, 1)}
                 for d, e, x in zip(pts.index, pts["equity"], pts["exposure"]))


def equity_curve(start: str = "2018-01-01", cost_bps: float = 20.0) -> list[dict]:
    return list(_curve_json(start, cost_bps))


#: Frozen research results. Every number here is reproduced by research/run_validation.py.
EVIDENCE = {
    "headline": ("Two systems were built and tested on real Binance data with trading costs. "
                 "One failed. The one that remains is a slow, unleveraged allocator that controls "
                 "drawdown — not a money machine."),
    "intraday": {
        "verdict": "rejected",
        "summary": ("Intraday indicator patterns (trend pullback, breakout, range fade) lost money "
                    "after costs in every test, including a sealed holdout that was never used to "
                    "choose anything."),
        "train_2021_2023": {"trades": 1322, "expectancy_r": -0.183, "net_r": -241.5, "timeframe": "1h"},
        "holdout_2024_2025": [
            {"timeframe": "1h", "symbol": "BTC", "trades": 296, "expectancy_r": -0.164, "p_no_edge": 0.994},
            {"timeframe": "1h", "symbol": "ETH", "trades": 302, "expectancy_r": -0.245, "p_no_edge": 0.999},
            {"timeframe": "1h", "symbol": "SOL", "trades": 300, "expectancy_r": -0.146, "p_no_edge": 0.986},
            {"timeframe": "4h", "symbol": "BTC", "trades": 70, "expectancy_r": -0.071, "p_no_edge": 0.692},
        ],
        "why": ("Each trade cost about 20 basis points round trip. The average screened setup was "
                "worth less than that in expected value, so more trading only produced more losses. "
                "The parameter grid was not re-tuned to hide this."),
    },
    "core": {
        "verdict": "shipped, with limits",
        "full_history_2018_2025": {"cagr_pct": 31.6, "sharpe": 1.02, "max_dd_pct": 47.7,
                                   "avg_exposure_pct": 30.9, "cost_drag_pct": 4.7},
        "walk_forward": {"windows": 5, "is_mean_sharpe": 1.28, "oos_mean_sharpe": 0.20,
                         "efficiency": 0.15, "pct_windows_profitable": 40.0,
                         "composite_oos_return_pct": -23.4},
        "holdout_2023_2025": {"cagr_pct": 15.5, "sharpe": 0.62, "max_dd_pct": 31.5,
                              "btc_cagr_pct": 74.1, "btc_max_dd_pct": 32.0},
        "pregistered": {"beta_cagr_pct": 31.5, "beta_sharpe": 0.98, "beta_max_dd_pct": 28.2,
                        "timing_cagr_pct": 37.9, "timing_sharpe": 1.09, "timing_max_dd_pct": 28.2,
                        "equal_weight_buy_hold_cagr_pct": 62.6,
                        "equal_weight_buy_hold_max_dd_pct": 51.5},
        "cost_sensitivity": [{"cost_bps": 10, "sharpe": 1.03}, {"cost_bps": 20, "sharpe": 1.02},
                             {"cost_bps": 35, "sharpe": 1.00}],
        "honest_summary": [
            "Costs hardly matter here: the edge (or lack of it) is not cost-sensitive at 10–35 bps.",
            "Walk-forward efficiency was 0.15 — the in-sample advantage did not carry into the next year.",
            "In the sealed 2023–2025 holdout it made 15.5% a year while Bitcoin made 74%: it lost to "
            "simply holding Bitcoin in that window.",
            "What it did do reliably is cut drawdown: volatile-targeted exposure turned a 52% "
            "drawdown (equal-weight buy & hold) into 28%.",
            "The momentum ranking added almost nothing over plain equal-weight exposure "
            "(22.0% vs 21.5% mean yearly across 5 out-of-sample years): the value is in the risk "
            "layer, not the signal.",
        ],
    },
    "risk_layer": {
        "verdict": "the part that is actually proven",
        "rules": [
            "0.5% of equity risked per trade, 2% total portfolio heat",
            "hard stop at the daily loss limit and at a 10% drawdown",
            "position size never increased to clear an exchange minimum — the trade is skipped",
            "no martingale, no grid, no averaging down",
            "long-only, no leverage, no shorting on spot",
        ],
    },
    "what_this_is_not": [
        "Not a guarantee, and not a prediction. Past results on Binance data do not repeat.",
        "Not a high-frequency system: it makes roughly one decision a month.",
        "Not proven to beat buy-and-hold across all windows — it demonstrably did not in 2023–2025.",
        "Not live-enabled by default. Paper trading is the default; live needs explicit authorization.",
    ],
}


def evidence() -> dict:
    return EVIDENCE


def strategy_registry() -> dict:
    """Every strategy family the platform knows about, with its test verdict."""
    return {
        "core": {"label": "Core — trend + momentum allocator", "status": "active",
                 "timeframe": "1d", "enabled_by_default": True,
                 "note": "Long-only, unlevered, monthly decisions, drawdown-controlled."},
        "trend_pullback": {"label": "Trend pullback", "status": "research-only", "timeframe": "1h/4h",
                           "enabled_by_default": False,
                           "note": "Measured expectancy −0.183R at 1h after costs. Kept for research, "
                                   "not recommended for money."},
        "breakout": {"label": "Breakout expansion", "status": "research-only", "timeframe": "1h/4h",
                     "enabled_by_default": False,
                     "note": "Mildly positive at 4h on a 37-trade sample (too small to trust); negative at 1h."},
        "range_fade": {"label": "Range fade", "status": "research-only", "timeframe": "1h/4h",
                       "enabled_by_default": False,
                       "note": "Negative in every sample with enough trades."},
    }
