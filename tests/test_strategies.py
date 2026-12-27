from trading_engine.config import InstrumentConfig
from trading_engine.models import Side, SymbolInfo
from trading_engine.strategies import REGISTRY
from trading_engine.technical_analysis.snapshot import prepare, snapshot_at
from conftest import make_trend_df, make_wavy_trend_df


INFO = SymbolInfo(symbol="EURUSD", digits=5, point=0.00001, tick_size=0.00001, tick_value=1.0,
                  contract_size=100000, volume_min=0.01, volume_max=100, volume_step=0.01,
                  spread_points=10, bid=1.0999, ask=1.1001)
CFG = InstrumentConfig("EURUSD")


def all_signals(df, cfg=CFG):
    prep = prepare(df)
    out = []
    for i in range(210, len(prep)):
        snap = snapshot_at(prep, i)
        for name, cls in REGISTRY.items():
            s = cls().evaluate("EURUSD", snap, INFO, cfg)
            if s: out.append((i, name, s))
    return out


def test_all_strategies_registered():
    assert set(REGISTRY) == {"scalping", "trend_following", "ma_crossover", "rsi_reversal",
                             "macd_confirmation", "breakout", "multi_timeframe"}


def test_trend_strategy_buys_in_uptrend(wavy_uptrend):
    sigs = [s for _, n, s in all_signals(wavy_uptrend) if n == "trend_following"]
    assert sigs, "trend follower should fire in a pullback uptrend"
    assert all(s.side is Side.BUY for s in sigs)


def test_trend_strategy_sells_in_downtrend(wavy_downtrend):
    sigs = [s for _, n, s in all_signals(wavy_downtrend) if n == "trend_following"]
    assert sigs and all(s.side is Side.SELL for s in sigs)


def test_signals_have_valid_geometry():
    df = make_wavy_trend_df()
    for _, name, s in all_signals(df):
        if s.side is Side.BUY:
            assert s.stop_loss < s.entry < s.take_profit, name
        else:
            assert s.take_profit < s.entry < s.stop_loss, name
        assert s.risk_reward >= 1.5, (name, s.risk_reward)


def test_flat_market_is_mostly_quiet(flat_df):
    sigs = all_signals(flat_df)
    assert len(sigs) < 10, f"flat market produced {len(sigs)} signals"


def test_strategies_are_deterministic(wavy_uptrend):
    a = all_signals(wavy_uptrend)
    b = all_signals(wavy_uptrend)
    assert [(i, n, s.side, s.entry) for i, n, s in a] == [(i, n, s.side, s.entry) for i, n, s in b]


def test_indicator_confluence_recorded(wavy_uptrend):
    for _, name, s in all_signals(wavy_uptrend):
        assert s.confluence, f"{name} should document confluence"
        assert s.reasons, f"{name} should document reasoning"
