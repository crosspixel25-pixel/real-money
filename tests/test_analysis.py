"""Advanced analysis: indicators, price action, volume profile, derivatives arithmetic, statistics.

These tests check *arithmetic and definitions*, not opinions. Where a number can be worked out by hand,
the test works it out by hand.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from trading_engine import indicators as ind
from trading_engine.analysis import derivatives as dv
from trading_engine.analysis import significance as sig
from trading_engine.analysis import structure as st


def frame(closes, vol=None, spread=1.0):
    closes = list(map(float, closes))
    vol = vol if vol is not None else [100.0] * len(closes)
    return pd.DataFrame({
        "open": closes, "high": [c + spread for c in closes],
        "low": [c - spread for c in closes], "close": closes, "volume": list(map(float, vol)),
    }, index=pd.date_range("2024-01-01", periods=len(closes), freq="h"))


def candles(opens, closes, vol=None):
    """Real OHLC bodies — needed for anything that looks at candle colour or wicks."""
    hi = [max(o, c) + 1 for o, c in zip(opens, closes)]
    lo = [min(o, c) - 1 for o, c in zip(opens, closes)]
    return pd.DataFrame({"open": list(map(float, opens)), "high": hi, "low": lo,
                         "close": list(map(float, closes)),
                         "volume": list(map(float, vol or [100] * len(opens)))},
                        index=pd.date_range("2024-01-01", periods=len(opens), freq="h"))


# ───────────────────────── indicators ─────────────────────────
def test_sma_and_ema_by_hand():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    assert ind.sma(s, 3).iloc[-1] == pytest.approx(4.0)          # (3+4+5)/3
    # EMA alpha = 2/(n+1) = 0.5 for n=3, seeded at the first value
    e = ind.ema(s, 3)
    assert e.iloc[0] == pytest.approx(1.0)
    assert e.iloc[1] == pytest.approx(1.0 + 0.5 * (2 - 1.0))
    assert e.iloc[-1] == pytest.approx(4.0625, abs=1e-9)


def test_rsi_extremes_and_midpoint():
    rising = pd.Series(np.arange(1, 40), dtype=float)
    assert ind.rsi(rising, 14).iloc[-1] == pytest.approx(100.0)   # never a down bar
    falling = pd.Series(np.arange(40, 1, -1), dtype=float)
    assert ind.rsi(falling, 14).iloc[-1] == pytest.approx(0.0)
    flat = pd.Series([5.0] * 40)
    assert ind.rsi(flat, 14).iloc[-1] == pytest.approx(50.0)      # no change → neutral, not 100


def test_stochastic_is_bounded_and_reacts():
    df = frame(list(np.linspace(100, 120, 40)))
    k = ind.stochastic(df)["k"]
    assert ((k >= 0) & (k <= 100)).all()
    assert k.iloc[-1] > 80          # closing near the top of the range


def test_ichimoku_tenkan_is_a_range_midpoint():
    df = frame(list(np.linspace(100, 150, 60)), spread=2)
    state = ind.ichimoku(df)["state"]
    hi = df["high"].tail(9).max()
    lo = df["low"].tail(9).min()
    assert state["tenkan"] == pytest.approx((hi + lo) / 2)
    assert state["tenkan_above_kijun"] is True
    assert "not a forward forecast" in state["note"]


def test_fibonacci_levels_sit_inside_the_range():
    df = frame([100, 150, 120, 140])
    fib = ind.fibonacci(df)
    assert fib["high"] == pytest.approx(151) and fib["low"] == pytest.approx(99)
    for level in fib["levels"].values():
        assert fib["low"] <= level <= fib["high"]
    # a 0.5 retracement of an up leg is exactly halfway
    assert fib["levels"]["0.500"] == pytest.approx((151 + 99) / 2)


def test_vwap_equals_the_mean_price_when_volume_is_constant():
    df = frame([10, 20, 30], vol=[5, 5, 5], spread=0)   # typical price == close
    assert ind.vwap(df).iloc[-1] == pytest.approx(20.0)


# ───────────────────────── swings & structure ─────────────────────────
ZIGZAG = [100, 104, 108, 110, 108, 106, 105, 110, 115, 118, 120, 119, 116, 113, 112, 118, 124, 128, 130]


def zigzag():
    """A clean up-trend: 100 → 110 → 105 → 120 → 112 → 130."""
    return frame(ZIGZAG)


def test_swing_is_only_confirmed_after_the_right_bars():
    df = zigzag()
    sw = st.swings(df, left=2, right=2)
    assert sw, "expected some swings"
    for s in sw:
        assert s.confirmed_at == s.index + 2          # no look-ahead, ever
        assert 0 <= s.index < len(df) - 2


def test_uptrend_structure_reads_up():
    df = zigzag()
    ms = st.market_structure(df)
    assert ms["bias"] == "up"
    assert ms["higher_high"] and ms["higher_low"]


def test_structure_says_unknown_without_enough_swings():
    ms = st.market_structure(frame([100, 101, 100.5]))
    assert ms["bias"] == "unknown"
    assert "not enough" in ms["note"]


def test_break_of_structure_detects_the_break_and_direction():
    # swing high 111 at bar 2, swing low 102 at bar 6, then a close above 111
    closes = [100, 105, 110, 107, 106, 104, 103, 109, 113, 117, 121, 126, 130]
    df = frame(closes)
    sw = [st.Swing(2, 111.0, "high", 5), st.Swing(6, 102.0, "low", 9)]
    b = st.break_of_structure(df, sw)
    assert b["event"] in ("BOS", "CHoCH")
    assert b["direction"] == "up"
    assert b["bar"] == 8 and b["level"] == pytest.approx(111.0)   # first close above 111


def test_break_of_structure_works_from_real_swings_on_a_long_series():
    df = frame(ZIGZAG + [124, 120, 118, 116])            # roll over after the top
    b = st.break_of_structure(df)                        # default swing detection
    assert b["event"] in ("BOS", "CHoCH", "none")
    if b["event"] != "none":
        assert b["direction"] in ("up", "down")


def test_break_of_structure_says_none_inside_the_range():
    df = frame([100, 102, 101, 102, 101, 102, 101])
    assert st.break_of_structure(df)["event"] == "none"


def test_fair_value_gap_needs_a_real_gap():
    # bar 0 high 101, bar 2 low 110 → a bullish gap between them
    df = pd.DataFrame({"open": [100, 100, 111], "high": [101, 105, 115],
                       "low": [99, 100, 110], "close": [100, 104, 114], "volume": [1, 1, 1]})
    gaps = st.fair_value_gaps(df)
    assert len(gaps) == 1 and gaps[0]["kind"] == "bullish"
    assert gaps[0]["bottom"] == pytest.approx(101) and gaps[0]["top"] == pytest.approx(110)
    assert st.fair_value_gaps(frame([100, 101, 102])) == []


def test_order_block_is_the_last_opposite_candle_before_the_break():
    # bar 0 is a down candle; the swing high sits at bar 1, so bar 0 is the last opposite candle
    opens = [100, 105, 104, 103, 102, 108, 112, 118]
    closes = [99, 104, 103, 102, 101, 110, 116, 124]
    df = candles(opens, closes)
    sw = [st.Swing(1, 106.0, "high", 4)]
    blocks = st.order_blocks(df, sw, limit=3)
    assert blocks, "expected at least one order block"
    bull = [b for b in blocks if b["kind"] == "bullish"][0]
    assert bull["bar"] == 0
    assert bull["bottom"] == pytest.approx(98.0) and bull["top"] == pytest.approx(101.0)
    assert bull["level"] == pytest.approx(106.0)


def test_liquidity_sweep_is_a_wick_beyond_a_swing_that_closes_back():
    closes = [100, 105, 110, 108, 106, 104, 112, 109]
    highs = [101, 106, 111, 109, 113, 105, 108, 110]      # bar 4 wicks above the 111 swing high
    lows = [99, 104, 109, 107, 105, 103, 111, 108]
    df = pd.DataFrame({"open": closes, "high": highs, "low": lows,
                       "close": closes, "volume": [1] * len(closes)})
    sw = [st.Swing(2, 111.0, "high", 3)]          # known to be a swing from bar 3 onward
    sweeps = st.liquidity_sweeps(df, sw, tolerance_pct=0.05)
    assert any(s["swept"] == "high" for s in sweeps)
    s = [x for x in sweeps if x["swept"] == "high"][0]
    assert s["level"] == pytest.approx(111)
    assert s["closed_at"] < s["level"]


# ───────────────────────── volume profile ─────────────────────────
def test_volume_profile_puts_the_poc_where_the_volume_is():
    closes = [100] * 60 + [110] * 5
    vol = [10] * 60 + [500] * 5                 # almost all volume at 110
    df = frame(closes, vol=vol, spread=0.5)
    vp = st.volume_profile(df, bins=10)
    assert vp["available"] is True
    assert abs(vp["poc"] - 110) <= 2
    assert vp["value_area_low"] <= vp["poc"] <= vp["value_area_high"]


def test_volume_profile_refuses_a_series_with_no_volume():
    df = frame([100, 101, 102, 103, 104], vol=[0, 0, 0, 0, 0])
    vp = st.volume_profile(df)
    assert vp["available"] is False
    assert "volume" in vp["reason"]


# ───────────────────────── derivatives ─────────────────────────
def test_funding_interval_nobody_assumes():
    m = dv.per_interval(0.0001, 8)                       # 0.01% per 8h, the Binance default
    assert m["pct_per_interval"] == pytest.approx(0.01)
    assert m["intervals_per_day"] == pytest.approx(3.0)
    assert m["pct_per_day"] == pytest.approx(0.03)
    assert m["apr_pct"] == pytest.approx(10.95)
    assert m["who_pays"] == "longs pay shorts"
    hourly = dv.per_interval(0.0001, 1)
    assert hourly["intervals_per_day"] == pytest.approx(24.0)
    assert hourly["apr_pct"] > m["apr_pct"]              # same rate, shorter interval = more often


def test_negative_funding_says_shorts_pay():
    assert dv.per_interval(-0.0002, 8)["who_pays"] == "shorts pay longs"


def test_cost_of_holding_is_rate_times_notional_times_intervals():
    c = dv.cost_of_holding(0.0001, 10_000, 3, 8)
    assert c["cost"] == pytest.approx(3.0)               # 0.01% of 10,000 × 3
    assert c["cost_pct_of_notional"] == pytest.approx(0.03)


def test_funding_zscore_needs_history_and_says_extreme_when_it_is():
    assert dv.zscore(0.0001, [0.0001] * 5)["available"] is False
    flat = dv.zscore(0.0001, [0.0001] * 12)
    assert flat["available"] is False and "constant" in flat["reason"]
    hist = [-0.0001, 0.0, 0.0001, 0.0002, 0.0, -0.00005, 0.00005, 0.0001, 0.0, 0.0002]
    assert dv.zscore(0.002, hist)["reading"] == "extreme"


def test_basis_in_basis_points():
    b = dv.basis_bps(100.5, 100.0)
    assert b["bps"] == pytest.approx(50.0) and "premium" in b["state"]
    assert dv.basis_bps(99.5, 100.0)["bps"] == pytest.approx(-50.0)
    assert dv.basis_bps(100, 0)["available"] is False


def test_open_interest_needs_two_points():
    assert dv.open_interest_reading(1000, [])["available"] is False
    r = dv.open_interest_reading(1100, [1000, 1050])
    assert r["change_pct"] == pytest.approx(10.0)


def test_funding_summary_is_honest_about_missing_data():
    s = dv.summary(None)
    assert s["available"] is False and "spot" in s["note"]
    s2 = dv.summary(0.0001)                           # venue did not state the interval
    assert "assumed 8h" in s2["interval_source"]
    s3 = dv.summary(0.0001, interval_hours=4)
    assert s3["interval_source"] == "venue" and s3["intervals_per_day"] == pytest.approx(6.0)


# ───────────────────────── statistics ─────────────────────────
def test_permutation_test_is_unimpressed_by_noise():
    rng = np.random.default_rng(0)
    noise = list(rng.choice([-1.0, 1.0], size=120))
    out = sig.permutation_test(noise, iterations=400)
    assert out["available"] and out["p_value"] > 0.05
    assert out["verdict"] == "cannot be distinguished from luck"


def test_permutation_test_credits_a_consistent_edge():
    steady = [0.5] * 60 + [-0.1] * 20
    out = sig.permutation_test(steady, iterations=400)
    assert out["p_value"] < 0.05
    assert "unlikely to be luck" in out["verdict"]


def test_small_samples_get_a_refusal_not_a_number():
    assert sig.permutation_test([1.0] * 5)["available"] is False
    assert sig.bootstrap_ci([1.0] * 5)["available"] is False
    assert sig.probabilistic_sharpe([0.1] * 10)["available"] is False


def test_bootstrap_interval_straddles_zero_for_noise():
    rng = np.random.default_rng(1)
    noise = list(rng.normal(0, 1, 80))
    out = sig.bootstrap_ci(noise, iterations=400)
    assert out["ci_low"] < 0 < out["ci_high"]
    assert out["straddles_zero"] is True


def test_drawdown_series_measures_peak_to_trough():
    out = sig.drawdown_series([100, 120, 90, 130])
    assert out["max_drawdown"] == pytest.approx(30.0)
    assert out["max_drawdown_pct"] == pytest.approx(25.0)


def test_probabilistic_sharpe_rises_with_consistency():
    rng = np.random.default_rng(2)
    noisy = list(rng.normal(0.1, 1.5, 200))
    clean = list(rng.normal(0.1, 0.3, 200))
    assert sig.probabilistic_sharpe(clean)["prob_sharpe_above_benchmark"] > \
           sig.probabilistic_sharpe(noisy)["prob_sharpe_above_benchmark"]
