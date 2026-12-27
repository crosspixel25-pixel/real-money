from datetime import datetime, timezone
from trading_engine.sessions import current_session, session_open
from trading_engine.config import RiskConfig, EngineConfig, DEFAULT_INSTRUMENTS
import pytest


def test_session_detection():
    # Wednesday 10:00 UTC = London (and Tokyo overlap in winter)
    assert "london" in current_session(datetime(2025, 1, 8, 10, tzinfo=timezone.utc))
    # Sunday = closed
    assert current_session(datetime(2025, 1, 5, 12, tzinfo=timezone.utc)) == "closed"


def test_session_open_filter():
    ny = datetime(2025, 1, 8, 15, tzinfo=timezone.utc)
    assert session_open(["new_york"], ny)
    assert not session_open(["tokyo"], ny)


def test_risk_config_validation():
    with pytest.raises(AssertionError):
        RiskConfig(risk_per_trade_pct=5)
    with pytest.raises(AssertionError):
        RiskConfig(max_daily_loss_pct=10)


def test_default_instruments_cover_all_asset_classes():
    classes = {c.asset_class for c in DEFAULT_INSTRUMENTS}
    assert {"forex", "metal", "crypto", "index"}.issubset(classes)


def test_defaults_match_specification():
    cfg = EngineConfig()
    assert cfg.risk.risk_per_trade_pct == 0.25
    assert cfg.risk.max_daily_loss_pct == 1.0
    assert cfg.risk.max_open_positions == 1
    assert cfg.risk.max_trades_per_day == 3
    assert cfg.risk.max_drawdown_pct == 5.0
    assert cfg.risk.min_risk_reward == 2.0
    assert cfg.initial_capital < 100
