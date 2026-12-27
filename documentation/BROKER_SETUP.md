# Connecting MetaTrader 5

The `MetaTrader5` Python package is **Windows-only** and talks to a locally running MT5 terminal.
Run the execution service on a Windows VPS next to the terminal; run the DB + API + dashboard
anywhere.

## 1. Broker & demo account

1. Open a **demo** account with a broker that supports the instruments you want
   (Forex, metals, crypto CFDs, indices, stock CFDs). Availability differs per broker — the bot
   discovers what is actually tradable via `symbols_get()` and never assumes a symbol exists.
2. Prefer a **cent / micro account** if your equity is under $100: with a standard account the
   minimum lot (0.01) frequently risks more than 0.25% of a small balance, and the risk engine
   will (correctly) skip every trade. The dashboard's *Position-size feasibility* panel shows
   exactly which instruments fit your budget.
3. Never give the bot withdrawal rights. Use an **investor (read-only) password for analysis
   only** if you want extra safety, but note it cannot place orders.

## 2. Windows VPS

1. 2 vCPU / 4 GB RAM / 40 GB SSD is enough for ~10 instruments on M15.
2. Install the broker's MT5 terminal, log in to the demo account manually **once**.
3. In MT5: `Tools ▸ Options ▸ Expert Advisors` → enable *Allow automated trading*.
   Turn on the **Algo Trading** toolbar button. Keep the terminal running (no sleep).
4. Install Python 3.12 x64, then:

```powershell
cd C:\bomeki
pip install -r backend/requirements.txt
pip install MetaTrader5==5.0.4874
```

5. Configure `.env`:

```ini
TRADING_MODE=paper
DATA_SOURCE=mt5
MT5_PATH=C:\Program Files\YourBroker MT5\terminal64.exe
MT5_LOGIN=12345678
MT5_PASSWORD=your-demo-password
MT5_SERVER=YourBroker-Demo
```

Leave `MT5_LOGIN` empty to attach to the terminal that is already logged in.

6. Start the service:

```powershell
uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

7. Verify: `GET /health` should report `"broker": "MetaTrader5", "simulated": false`.

## 3. Symbols

MT5 brokers suffix symbols (`EURUSDm`, `EURUSD.raw`, `XAUUSD.pro`). `MT5Broker.symbol_info()`
tries the configured name and common suffixes automatically; discovered names are used for all
subsequent calls. Adjust `config/instruments.yaml` if your broker uses something unusual.

## 4. Paper → Live checklist

- [ ] Paper mode ran for ≥ 2 weeks with no unhandled exceptions
- [ ] `pytest` green
- [ ] Broker account is the intended one (check `account.login` and `account.mode` in `/health`)
- [ ] Risk limits re-checked against real equity
- [ ] Feasibility panel: instruments you enable are `feasible: true`
- [ ] VPS has a UPS / auto-restart and MT5 auto-login
- [ ] Set `TRADING_MODE=live`, restart, then type the authorization phrase in Settings
- [ ] Watch the first trades manually; use **Emergency stop** and **Close all** to test them on demo first

Live trading is refused at startup until the exact phrase is supplied:
`I UNDERSTAND THE RISK AND AUTHORIZE LIVE TRADING`.
