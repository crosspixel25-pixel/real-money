# Deployment

## A. Supporting services with Docker (any Linux host)

```bash
cp .env.example .env
# set POSTGRES_PASSWORD, SECRET_KEY, TRADING_MODE=paper, DATA_SOURCE=mt5 (if API host has MT5) etc.
docker compose -f docker/docker-compose.yml up -d --build
docker compose logs -f api
```

* PostgreSQL initialises from `database/schema.sql` + `database/seed.sql` on first boot.
* API: `http://host:8000` (`/health`, `/docs`), dashboard: `http://host:3000`.
* Put both behind TLS (Caddy/nginx). Restrict `/api/*` to your IP if possible.

## B. MT5 execution service (Windows VPS)

Follow `documentation/BROKER_SETUP.md`. Either run everything on the VPS (simplest) or run only
the API there and point the dashboard at it (`BACKEND_URL=https://vps-host:8000`).

## C. Recommended topology

```
[Laptop/phone: browser] ──HTTPS──► [Next.js] ──► [FastAPI + Postgres]  (Linux VPS)
                                                        │ HTTPS/private net
                                                        ▼
                                              [MT5 executor + terminal] (Windows VPS)
```

If you split the API and executor you must add a secure transport for the engine RPC; the current
build runs the engine inside the API process, which is the simplest auditable setup — keep them
together unless you know what you are doing.

## D. Operations

| Task | Command |
|---|---|
| Health | `curl localhost:8000/health` |
| Logs (DB) | `GET /api/logs` or the `system_logs` table |
| Logs (file) | `logs/bomeki.log` (rotating 5×5 MB) |
| Backup | `pg_dump bomeki > backup.sql` (daily, off-box) |
| Restart engine | `POST /api/engine/stop` then `/start` |
| Kill switch | Dashboard ▸ Emergency stop, or `POST /api/engine/emergency-stop` |

## E. Hardening checklist

- [ ] `SECRET_KEY` = 64 random hex chars, stored in a secret manager
- [ ] `SEED_DEMO_USER=false`, `DEMO_PASSWORD` changed or demo user deleted
- [ ] TLS everywhere; `CORS_ORIGINS` pinned to the dashboard origin
- [ ] Postgres not exposed publicly; strong password; daily backups
- [ ] OS firewall: only 443 (and 8000 over private net) open
- [ ] MT5 account is a demo until the checklist in BROKER_SETUP.md is complete
- [ ] Alerting on `GET /api/health` → `engine.healthy == false`
- [ ] Clock sync (NTP) — session logic and timestamps assume UTC
