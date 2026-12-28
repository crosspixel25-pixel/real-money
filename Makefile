# uses the project virtualenv when ./install.sh created one, system python otherwise
PY := $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)

.PHONY: help quickstart install dev start api web test lint backtest docker-up docker-down

help:
	@echo "BOMEKI AI TRADING BOT"
	@echo "  make quickstart  ONE COMMAND: install everything, print your password"
	@echo "  make dev         start API (:8000) + dashboard (:3000) together"
	@echo "  make install     install python + node dependencies"
	@echo "  make api         run FastAPI on :8000"
	@echo "  make web         run dashboard on :3000"
	@echo "  make test        run the pytest suite"
	@echo "  make backtest    quick EURUSD strategy comparison"
	@echo "  make docker-up   start postgres + api + dashboard"

quickstart:
	./install.sh

install:
	$(PY) -m pip install -r backend/requirements-dev.txt && cd frontend && npm install

# same thing in one window, with port checks and your login printed
dev:
	./start.sh

start:
	./start.sh

api:
	@set -a; . ./.env; set +a; $(PY) -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload

web:
	cd frontend && BACKEND_URL=http://127.0.0.1:8000 npm run dev

test:
	$(PY) -m pytest tests -q

backtest:
	$(PY) -c "from trading_engine.backtesting import Backtester, BacktestConfig; \
from trading_engine.backtesting.data import synth_history; \
import json; df=synth_history('EURUSD','M15',3000); \
print(json.dumps(Backtester(BacktestConfig()).compare(df), indent=2))"

docker-up:
	docker compose -f docker/docker-compose.yml up -d --build

docker-down:
	docker compose -f docker/docker-compose.yml down
