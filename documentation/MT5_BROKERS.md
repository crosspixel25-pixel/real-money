# Which MetaTrader 5 brokers work — the honest answer

**All of them, and none of them.** The platform talks to MT5 through the standard terminal protocol, so
any broker whose terminal you can log into *can* work. What breaks integrations is never the brand —
it is **how that broker names its instruments** and what it allows an automated client to do.

Anyone shipping a "supported brokers" list is really shipping a list of accounts they happened to
test. This document gives you something better: a three-minute check that tells you the truth about
*your* account, and a way to judge whether the broker is safe to use at all.

---

## 1. What actually has to match

| Requirement | What it means | Where the app checks it |
| --- | --- | --- |
| The terminal runs | MetaTrader 5 must be running on a **Windows** host (`MetaTrader5` is a Windows-only package) with *Algo Trading* enabled | Set up → MT5 → **Test connection** |
| The login works | Account number, password, and the exact **server** name (e.g. `ICMarketsSC-Demo`) | same test, returns the terminal's own error |
| The symbols exist | Your broker's names must resolve to the engine's instruments — `EURUSD.a`, `EURUSDm`, `GOLD`, `WS30`, `USTEC` are all normal | **Symbol check** (see below) |
| The account allows trading | Some demo/prop accounts forbid EAs; some brokers require "automated trading" enabled per-account | Test connection reports `can_trade` |
| Minimum size is affordable | A $5-per-trade minimum on a $100 account is a $5 risk per trade — too much. The engine refuses rather than oversizing | the trade card states the risk in money before you confirm |

### Symbol naming — why it matters

The engine trades canonical names (`EURUSD`, `XAUUSD`, `US30`, `NAS100`). Brokers rename them:

| Instrument | Names you will actually see |
| --- | --- |
| Euro | `EURUSD`, `EURUSD.a`, `EURUSDm`, `EURUSD.pro`, `#EURUSD`, `EURUSD_i` |
| Gold | `XAUUSD`, `GOLD`, `GOLD.a`, `GOLD#`, `XAUUSD.pro` |
| Dow Jones | `US30`, `DJ30`, `WS30`, `USA30`, `DOWJONES` |
| Nasdaq 100 | `NAS100`, `USTEC`, `US100`, `NDX100` |
| S&P 500 | `SPX500`, `US500`, `SP500` |
| DAX | `GER40`, `DE40`, `GER30`, `DAX40` |
| Oil | `USOIL`, `WTI`, `WTICASH`, `CRUDE`, `BRENT` |

The app resolves these automatically (`trading_engine/instruments/mapping.py`): exact match first,
then short prefixes/suffixes, then known aliases. When two broker symbols match equally well it
**reports the ambiguity instead of guessing** — picking the wrong instrument is not a risk worth
automating.

---

## 2. The three-minute check for your account

1. Set up → **MetaTrader 5** → login, password, server, terminal path → **Test connection**.
   You get the terminal's real answer, the account currency and whether trading is permitted.
2. Press **Check my symbol names** (`POST /api/accounts/{id}/symbol-map`). It asks the terminal what
   it offers and returns, for each instrument you trade:

```
EURUSD  → EURUSD.a     suffix    digits 5   spread 12 pts   min lot 0.01   step 0.01
XAUUSD  → GOLD.a       alias     digits 2   spread 22 pts   min lot 0.01   step 0.01
NAS100  → USTEC        exact     digits 1   spread 15 pts   min lot 0.10   step 0.10
US30    → (not offered)   → remove it from your watchlist, or ask the broker
```

3. Anything **unmapped** is not offered (or is named in a way nobody would guess): drop it from the
   watchlist. Anything **ambiguous** shows both candidates — pick one deliberately, in
   `config/instruments.yaml`.
4. Start the engine. If mapping changed any names, the start response lists them under
   `symbol_mapping`, and the Activity log records the ones the broker does not offer.

That is the whole compatibility story. There is no brand list to consult.

---

## 3. Judging the broker itself (the part that actually costs people money)

Compatibility is easy. Counterparty risk is not. Before funding anything:

1. **Find the legal entity, not the brand.** Open the broker's legal page and note the company name
   and its licence numbers per region. Brands operate several entities (`X Ltd` for the EU,
   `Y Ltd` offshore) offering very different protection.
2. **Verify the licence in the regulator's own register** — never on the broker's website alone:
   - UK — FCA Financial Services Register: <https://register.fca.org.uk>
   - EU — ESMA / national registers (CySEC: <https://www.cysec.gov.cy>, BaFin, Consob, …)
   - Australia — ASIC Professional Register: <https://asic.gov.au/online-services/search-asic-registers/>
   - South Africa — FSCA: <https://www.fsca.co.za>
   - US (futures/FX) — NFA BASIC: <https://www.nfa.futures.org/basicnet>
   - Offshore (many MT5 brands) — check what the licence actually promises; often little.
3. **Check what protection you get** in *your* country: negative-balance protection, segregated client
   funds, an investor compensation scheme, and leverage caps only exist where the licence requires
   them. Offshore entities frequently offer 500:1 leverage precisely because none of it applies.
4. **Read the money rules**: swap/financing rates, commission per lot, minimum deposit, and whether
   they allow scalping, hedging, EAs, and news trading — some accounts forbid exactly what a bot does.
5. **Test with the smallest possible account first.** One trade, one week. Withdrawal of a small
   amount, timed. If a withdrawal is slow or conditional, that is your answer about the broker, and
   it cost you almost nothing to learn.
6. **Red flags, in order of severity:** promises of guaranteed returns, "managed" returns with a
   profit split, no verifiable licence number, deposit-only crypto rails, pressure to increase the
   deposit, and any "account manager" who offers to trade for you.

---

## 4. Commonly used MT5 brokers — and why this list is not a recommendation

Traders routinely run MT5 accounts at Exness, IC Markets, Pepperstone, XM, HFM (HotForex), FXTM,
Admiral Markets, AvaTrade, OANDA, and Octa. They differ enormously in regulator, entity, spreads,
swap rates and whether EAs are welcome; two of them can share a name and offer completely different
legal protection depending on where you sign up.

So the app does not endorse any of them, and this document deliberately does not rank them. What it
does is make the check cheap: the connection test and the symbol map tell you whether an account is
usable in minutes, and Section 3 tells you whether it deserves your money.

---

## 5. What breaks in practice (and what the app says)

| Symptom | Cause | Message you will see |
| --- | --- | --- |
| `MetaTrader5 package is not installed` | Running on macOS/Linux, or the executor is not on Windows | *"Windows-only… deploy the execution service to a Windows VPS"* |
| Login fails | Wrong **server** name, expired demo, or the terminal is not running | the terminal's own error string |
| Prices exist but no trades | Symbol names do not match the watchlist | symbol map lists them as `unmapped` |
| `Invalid volume` / `Invalid stops` | Broker's min lot, lot step, or stop distance | engine refuses with the required minimum instead of oversizing |
| "Trade context busy" | Another EA or manual action in the same terminal | logged, retried next cycle |
| Works on demo, not live | Live account forbids EAs, or requires a setting on the broker's site | `can_trade: false` in the test result |

---

## 6. Bottom line

- **Compatibility:** any MT5 broker you can log into; the app resolves the names and tells you what
  is missing. No brand list needed.
- **Safety:** your job, not the app's. Verify the entity and licence in the regulator's register, test
  a small withdrawal, and never fund more than you would accept losing entirely.
- **The app's promise:** it will not pretend a symbol exists, will not oversize a trade to meet a
  minimum, and will not place an order it cannot explain.

*See also: `documentation/BROKER_SETUP.md` (terminal setup), `documentation/NEWS_GUARD.md` (event
blackout), `documentation/RISK_MANUAL.md` (sizing).*
