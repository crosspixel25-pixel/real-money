-- Reference rows. Safe to re-run.
INSERT INTO trading_strategies (name, description, enabled)
VALUES
 ('scalping', 'Fast EMA/BB touch scalp with tight ATR stop; spread sensitive', TRUE),
 ('trend_following', 'EMA stack + ADX trend continuation with RSI guard', TRUE),
 ('ma_crossover', 'EMA 9/21 crossover filtered by EMA200 regime', TRUE),
 ('rsi_reversal', 'RSI exhaustion reversal at Bollinger extreme', TRUE),
 ('macd_confirmation', 'MACD histogram flip confirmed by EMA21 and RSI', TRUE),
 ('breakout', 'Donchian breakout with volatility expansion', TRUE),
 ('multi_timeframe', 'Higher timeframe trend + lower timeframe trigger', TRUE)
ON CONFLICT (name) DO NOTHING;

INSERT INTO trading_instruments (symbol, asset_class, digits, point, tick_size, tick_value, contract_size,
                                 volume_min, volume_max, volume_step, max_spread_points, timeframe, sessions)
VALUES
 ('EURUSD','forex',5,0.00001,0.00001,1.0,100000,0.01,100,0.01,20,'M15','["london","new_york"]'),
 ('GBPUSD','forex',5,0.00001,0.00001,1.0,100000,0.01,100,0.01,25,'M15','["london","new_york"]'),
 ('USDJPY','forex',3,0.001,0.001,0.68,100000,0.01,100,0.01,25,'M15','["tokyo","london"]'),
 ('XAUUSD','metal',2,0.01,0.01,1.0,100,0.01,50,0.01,35,'M15','["london","new_york"]'),
 ('XAGUSD','metal',3,0.001,0.001,1.0,5000,0.01,50,0.01,40,'M15','["london","new_york"]'),
 ('BTCUSD','crypto',1,1,1,1.0,1,0.01,10,0.01,500,'M15','["sydney","tokyo","london","new_york"]'),
 ('ETHUSD','crypto',2,0.01,0.01,1.0,1,0.01,50,0.01,300,'M15','["sydney","tokyo","london","new_york"]'),
 ('US30','index',1,1,1,1.0,1,0.1,50,0.1,300,'M15','["new_york"]'),
 ('NAS100','index',1,1,1,1.0,1,0.1,50,0.1,300,'M15','["new_york"]'),
 ('SPX500','index',1,1,1,1.0,1,0.1,50,0.1,200,'M15','["new_york"]')
ON CONFLICT (symbol) DO NOTHING;
