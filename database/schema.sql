-- BOMEKI AI TRADING BOT - PostgreSQL schema
-- The SQLAlchemy models in backend/app/models.py are the source of truth;
-- this file is the canonical DDL for DBAs and for provisioning with psql.

CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(120) DEFAULT '',
    role VARCHAR(20) DEFAULT 'trader',
    is_active BOOLEAN DEFAULT TRUE,
    live_trading_allowed BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS ix_users_email ON users(email);

CREATE TABLE IF NOT EXISTS broker_accounts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    label VARCHAR(80) DEFAULT 'MT5 Demo',
    broker VARCHAR(120) DEFAULT '',
    server VARCHAR(120) DEFAULT '',
    login INTEGER DEFAULT 0,
    credentials_enc TEXT DEFAULT '',
    terminal_path VARCHAR(255) DEFAULT '',
    account_type VARCHAR(20) DEFAULT 'demo',
    currency VARCHAR(8) DEFAULT 'USD',
    leverage INTEGER DEFAULT 500,
    is_active BOOLEAN DEFAULT TRUE,
    inverter_warning_ack BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trading_instruments (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(40) UNIQUE NOT NULL,
    asset_class VARCHAR(20) DEFAULT 'forex',
    digits INTEGER DEFAULT 5,
    point DOUBLE PRECISION DEFAULT 0.00001,
    tick_size DOUBLE PRECISION DEFAULT 0.00001,
    tick_value DOUBLE PRECISION DEFAULT 1.0,
    contract_size DOUBLE PRECISION DEFAULT 100000,
    volume_min DOUBLE PRECISION DEFAULT 0.01,
    volume_max DOUBLE PRECISION DEFAULT 100,
    volume_step DOUBLE PRECISION DEFAULT 0.01,
    max_spread_points DOUBLE PRECISION DEFAULT 30,
    enabled BOOLEAN DEFAULT TRUE,
    timeframe VARCHAR(8) DEFAULT 'M15',
    sessions JSONB DEFAULT '[]',
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trading_strategies (
    id SERIAL PRIMARY KEY,
    name VARCHAR(60) UNIQUE NOT NULL,
    description TEXT DEFAULT '',
    enabled BOOLEAN DEFAULT TRUE,
    params JSONB DEFAULT '{}',
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS trading_signals (
    id SERIAL PRIMARY KEY,
    symbol VARCHAR(40), side VARCHAR(6), strategy VARCHAR(60), timeframe VARCHAR(8),
    entry DOUBLE PRECISION, stop_loss DOUBLE PRECISION, take_profit DOUBLE PRECISION,
    quality DOUBLE PRECISION DEFAULT 0, risk_reward DOUBLE PRECISION DEFAULT 0,
    status VARCHAR(20) DEFAULT 'accepted', rejection_reason TEXT DEFAULT '',
    reasons JSONB DEFAULT '[]', confluence JSONB DEFAULT '[]', conflicts JSONB DEFAULT '[]',
    indicators JSONB DEFAULT '{}', ai_assessment JSONB DEFAULT '{}', risk_checks JSONB DEFAULT '{}',
    volume DOUBLE PRECISION DEFAULT 0, risk_amount DOUBLE PRECISION DEFAULT 0,
    bar_time VARCHAR(40) DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_signals_symbol_time ON trading_signals(symbol, created_at DESC);

CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    ticket INTEGER DEFAULT 0, symbol VARCHAR(40), side VARCHAR(6),
    volume DOUBLE PRECISION DEFAULT 0, price DOUBLE PRECISION DEFAULT 0,
    sl DOUBLE PRECISION DEFAULT 0, tp DOUBLE PRECISION DEFAULT 0,
    strategy VARCHAR(60) DEFAULT '', ok BOOLEAN DEFAULT FALSE, retcode INTEGER DEFAULT 0,
    message TEXT DEFAULT '', request JSONB DEFAULT '{}', created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS open_positions (
    id SERIAL PRIMARY KEY,
    ticket INTEGER UNIQUE, symbol VARCHAR(40), side VARCHAR(6),
    volume DOUBLE PRECISION, entry_price DOUBLE PRECISION, stop_loss DOUBLE PRECISION,
    take_profit DOUBLE PRECISION, current_price DOUBLE PRECISION DEFAULT 0,
    profit DOUBLE PRECISION DEFAULT 0, strategy VARCHAR(60) DEFAULT '',
    opened_at TIMESTAMPTZ DEFAULT NOW(), updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS closed_positions (
    id SERIAL PRIMARY KEY,
    ticket INTEGER, symbol VARCHAR(40), side VARCHAR(6), volume DOUBLE PRECISION,
    entry_price DOUBLE PRECISION, exit_price DOUBLE PRECISION, profit DOUBLE PRECISION,
    r_multiple DOUBLE PRECISION DEFAULT 0, strategy VARCHAR(60) DEFAULT '', reason VARCHAR(40) DEFAULT '',
    opened_at TIMESTAMPTZ, closed_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_closed_symbol_time ON closed_positions(symbol, closed_at DESC);

CREATE TABLE IF NOT EXISTS trading_history (
    id SERIAL PRIMARY KEY,
    kind VARCHAR(30), symbol VARCHAR(40) DEFAULT '', payload JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_history_kind_time ON trading_history(kind, created_at DESC);

CREATE TABLE IF NOT EXISTS risk_configs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(60) DEFAULT 'default',
    risk_per_trade_pct DOUBLE PRECISION DEFAULT 0.25,
    max_daily_loss_pct DOUBLE PRECISION DEFAULT 1.0,
    max_open_positions INTEGER DEFAULT 1,
    max_trades_per_day INTEGER DEFAULT 3,
    max_drawdown_pct DOUBLE PRECISION DEFAULT 5.0,
    min_risk_reward DOUBLE PRECISION DEFAULT 2.0,
    require_stop_loss BOOLEAN DEFAULT TRUE,
    active BOOLEAN DEFAULT TRUE,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, name)
);

CREATE TABLE IF NOT EXISTS account_performance (
    id SERIAL PRIMARY KEY,
    snapshot_at TIMESTAMPTZ DEFAULT NOW(),
    balance DOUBLE PRECISION DEFAULT 0, equity DOUBLE PRECISION DEFAULT 0,
    free_margin DOUBLE PRECISION DEFAULT 0, floating_pnl DOUBLE PRECISION DEFAULT 0,
    realised_pnl DOUBLE PRECISION DEFAULT 0, drawdown_pct DOUBLE PRECISION DEFAULT 0,
    open_positions INTEGER DEFAULT 0, trades_today INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS system_logs (
    id SERIAL PRIMARY KEY,
    level VARCHAR(12) DEFAULT 'info', source VARCHAR(40) DEFAULT 'engine',
    message TEXT, context JSONB DEFAULT '{}', created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_logs_level_time ON system_logs(level, created_at DESC);

CREATE TABLE IF NOT EXISTS application_settings (
    id SERIAL PRIMARY KEY,
    user_id INTEGER DEFAULT 0, key VARCHAR(80), value JSONB DEFAULT '{}',
    updated_at TIMESTAMPTZ DEFAULT NOW(), UNIQUE(user_id, key)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER DEFAULT 0, action VARCHAR(80), ip VARCHAR(60) DEFAULT '',
    user_agent VARCHAR(255) DEFAULT '', detail JSONB DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_sessions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER, jti VARCHAR(64) UNIQUE, ip VARCHAR(60) DEFAULT '',
    revoked BOOLEAN DEFAULT FALSE, created_at TIMESTAMPTZ DEFAULT NOW(),
    expires_at TIMESTAMPTZ
);
