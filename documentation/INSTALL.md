# Installing and connecting — the short version

Two commands get you a running bot. Everything after that is a choice you make inside the app.

```bash
./install.sh     # install once (make quickstart)
./start.sh       # start every time (make dev)
```

Nothing in either script connects to a broker, needs an API key, or places an order. You finish in
**practice mode**: real prices, simulated money, clearly labelled in the dashboard.

---

## 1. What `./install.sh` actually does

| Step | What happens | What it proves |
|---|---|---|
| 1 | checks `python3` ≥ 3.10 and `node` ≥ 18 | the machine can run the thing at all |
| 2 | writes `.env` **only if it does not exist**: readable password, random `SECRET_KEY`, SQLite database | no Postgres, no signup, nothing to configure |
| 3 | `pip install -r backend/requirements-dev.txt` into `.venv`, `npm install` in `frontend/` | dependencies are real, not assumed |
| 4 | creates the database tables | the app can start clean |
| 5 | runs the test suite (207 pass, 1 skip) | the install works, rather than "finished" |
| 6 | prints your password and the commands | you are not left guessing |

It stops at the first failure and tells you which step failed. Re-running it is safe: an existing
`.env` is never overwritten, and the database step is idempotent.

`./install.sh --no-test` skips step 5 (about 25 seconds) if you are in a hurry.

## 2. What `./start.sh` does

* Starts the API on `:8000` and the dashboard on `:3000` **in one terminal, with the same environment**.
* Refuses to start if a port is already taken, and says which one.
* Prints the trading mode and the password it will accept.
* `Ctrl-C` stops both. `--api-only` skips the dashboard, `--port` / `--api-port` change the ports.

The dashboard talks to the API through its own origin (`/api/...` is proxied to the API by
`frontend/next.config.mjs`), so you only ever open one address in the browser.

## 3. Then connect something — three levels, pick one

| Level | What you get | Where |
|---|---|---|
| **Practice simulator** (default) | simulated money, deterministic feed, nothing to connect | already running |
| **Live prices, no account** | real Binance public prices, still no money at risk, no API key | `Set up → Binance → "prices only"` |
| **Your own account** | orders reach the venue | `Set up → Connect` (Binance keys or MT5 login) |

The third level is deliberately a separate, slower step. When you connect Binance:

1. Create keys with **withdrawals OFF** and an **IP restriction** for the machine that runs the bot.
2. Start on **testnet** (`BINANCE_TESTNET=true`, which is the default in `install.sh`).
3. Paste them in `Set up → Connect`. They are encrypted before storage and **never shown again** —
   not by the API, not in a log, not in the UI.
4. Press **Test connection** before you press anything else. It reports back what the venue said.

MetaTrader 5 needs a Windows host running the terminal (the `MetaTrader5` python package is
Windows-only — it is commented out in `backend/requirements.txt` on purpose). Guide:
[`BROKER_SETUP.md`](BROKER_SETUP.md). If the terminal is not there, everything still runs in paper
mode and says so.

## 4. Your login

`install.sh` generates one readable password (`amber-ridge-4021` style) and writes it to `.env` as
`APP_PASSCODE`. That single password is the whole login — there is no email, no signup, no user list,
because this is a personal installation (`PERSONAL_MODE=1`).

Change it by editing `APP_PASSCODE` in `.env` and restarting. Keep `.env` out of git (it already is).

## 5. If something goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| `python3: command not found` | no python | macOS `brew install python` · Ubuntu `sudo apt install python3 python3-venv` · Windows use WSL |
| `node: command not found` / node 16 | no dashboard runtime | install Node 18+ from nodejs.org or via nvm |
| `something is already using port 8000` | another copy is running | stop it, or `./start.sh --api-port 8100 --port 3100` |
| dashboard shows "API unreachable" | API not up yet or crashed | look at the terminal; it prints the reason |
| `no .env yet — run ./install.sh first` | you skipped step one | run `./install.sh` |
| tests fail during install | something is genuinely wrong | read the output; the app still starts, but do not connect a real account until it passes |
| Binance calls return `451` | Binance geo-blocks this IP | expected from some hosts; paper mode degrades honestly and says so |

Ports, logs and state: the SQLite file is `bomeki_dev.db` in the repo root, logs are in `logs/`, and
the engine's persisted state is in `state/`.

## 6. Docker instead

```bash
make docker-up     # postgres + api + dashboard (docker/docker-compose.yml)
make docker-down
```

Use this when you want Postgres and a repeatable environment rather than a local SQLite file. The
Windows execution host for MetaTrader 5 has its own Dockerfile in `docker/`.
