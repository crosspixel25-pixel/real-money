.PHONY: help install dev api web test lint backtest docker-up docker-down

help:
	@echo "BOMEKI AI TRADING BOT"
	@echo "  make install     install python + node dependencies"
	@echo "  make api         run FastAPI on :8000"
	@echo "  make web         run dashboard on :3000"
	@echo "  make test        run the pytest suite"
	@echo "  make backtest    quick EURUSD strategy comparison"
	@echo "  make docker-up   start postgres + api + dashboard"

install:
	pip install -r backend/requirements.txt && cd frontend && npm install

api:
	@set -a; . ./.env; set +a; uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload

web:
	cd frontend && BACKEND_URL=http://127.0.0.1:8000 npm run dev

test:
	python -m pytest tests -q

backtest:
	python -c "from trading_engine.backtesting import Backtester, BacktestConfig; \
from trading_engine.backtesting.data import synth_history; \
import json; df=synth_history('EURUSD','M15',3000); \
print(json.dumps(Backtester(BacktestConfig()).compare(df), indent=2))"

docker-up:
	docker compose -f docker/docker-compose.yml up -d --build

docker-down:
	docker compose -f docker/docker-compose.yml down
