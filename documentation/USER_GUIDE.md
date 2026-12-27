# Using the dashboard — no trading experience needed

> **New here?** Read [`STRATEGY_EXPLAINED.md`](STRATEGY_EXPLAINED.md) first — it explains
> the whole system, and what the tests actually showed, without any jargon.

The short version: **the bot looks for trades, and if one passes every safety check it opens it with a stop-loss
already attached.** You do not have to watch charts, place orders, or close anything. Your job is to decide how much
it may risk, and to leave it alone.

---

## Linking accounts in one place

Open **Set up → All accounts**. Everything a venue needs lives in that single page:

| Column | What it does |
|---|---|
| **Link an account** | Pick a venue tile, then fill the form. Next to it a “what you need” checklist and a numbered “where to find it” guide for that venue. |
| **Paste key + secret together** | Optional box: paste both strings at once (space or newline separated) and they are split into the two fields for you. |
| **Use it right away** | One switch: link, check and point the engine at it in a single click. |
| **Linked accounts** | Every account with its environment (testnet / live keys / prices only), what it can do (buy only vs buy & sell), credentials hint, last connection check, and the buttons *test*, *use this*, *edit*, *remove*. |

Stress-free details: credentials are encrypted with Fernet, never returned by the API, and cannot be
removed while the bot is using them. A “prices only” account (no keys) is always available: real
Binance prices with practice money.

## Day mode

The ☀ / ☾ button in the header switches between night and day. The choice is stored per browser and
applied before the first paint, so there is no white flash. Numbers, charts, badges and warnings all
re-theme — nothing is left unreadable.

## The four screens you actually need

| Screen | What it is for |
|---|---|
| **Home** | What the bot is doing right now, in one sentence, plus what it did recently and why it skipped anything. |
| **Set up** | The four-step wizard that connects Binance or MetaTrader 5 (or keeps you on the practice simulator). |
| **Markets** | The markets the bot is watching, with a plain status: tradable, or why not. |
| **Settings** | Risk limits, and the live-trading authorization phrase. |

Everything else (Results, Test ideas, Detailed numbers, Risk limits, Activity log) is optional depth.

---

## First run: five minutes, no money

1. Sign in. You land on **Home** with a green **“Practice · no risk”** badge in the header.
2. Press **Set up** → choose **Practise with fake money** → **Continue** → **Save and check the connection**
   (nothing to fill in) → **Start the bot**.
3. Watch **Home** for a few minutes. You will see lines like:

   > *Skipped a trade · BTC buy — the smallest order this exchange allows would risk more than your per-trade limit,
   > so the bot skipped it.*

   That is not a malfunction. It is the rule you asked for: **never risk more than the limit**.

4. When you want real prices, re-open **Set up**, pick Binance Spot and continue **without** keys — the badge changes to
   “public data only (paper)”. You get real Binance prices with simulated fills.

---

## Reading the Home screen

| You see | It means |
|---|---|
| **Practising — no trade open** | The bot is scanning and has found nothing worth risking money on. Normal, most of the time. |
| **Practising — 1 open trade** | A trade is live. It already has a target and a stop-loss; it closes itself. |
| **Resting for today** | The daily loss limit was hit. Trading resumes tomorrow. This protects you from a bad day turning into a terrible one. |
| **Everything is stopped** | The emergency brake is on (the big red button, or the one in Settings). Nothing new opens. |
| *“If it hits the stop you lose about $0.18”* | The exact worst case of that trade. It cannot grow, because the stop is already placed. |
| *“Your worst case if every open trade hit its stop: $0.37”* | The total at risk right now, across all open trades. |

**Rule of thumb:** if that total is a number you would be upset to lose, lower the risk setting in **Settings** before
you go live.

---

## Connecting a real account

Binance and MetaTrader 5 differ in one important way: **Binance Spot cannot sell what you do not own**, so “sell”
setups are skipped there. Binance Futures and MT5 can go both ways.

1. **Set up → Binance — buy and sell what you own** (or Futures / MetaTrader 5) → **Continue**.
2. Paste the API key and secret. Keep **testnet** ticked for the first week.
   * On Binance: *Profile → API Management → Create API*, enable **Spot & Margin Trading**, leave **withdrawals
     disabled**, and set **Restrict access to trusted IPs** to your server's IP.
   * On MT5: account number, password, server, and the path to `terminal64.exe` (Windows only).
3. **Save and check the connection.** The bot makes one real authenticated call and reports, in plain words, what it
   could see. It also tells you whether the key can withdraw — **it must not be able to**.
4. **Start the bot.**

The full Binance walkthrough, including error codes, is in `BINANCE_SETUP.md`. MT5 is in `BROKER_SETUP.md`.

---

## Going live — the deliberate part

Live trading is off by default and there is no switch that can flip it accidentally:

1. Stay in paper mode for at least a week on testnet. Look at what the bot actually does.
2. Set `TRADING_MODE=live` on the server and restart. Until now, live was impossible.
3. Open **Settings**, read the sentence on screen, and type the authorization phrase exactly.
4. The header badge turns red: **“Live · real money”**. It stays red. There is no way to miss it.

If you ever want to stop: **Stop everything** (header) blocks all new trades; **Close all** (inside the ⋯ menu) closes
what is open. Neither is hidden behind a menu you cannot find.

---

## Words, in plain English

The header has a **“? what does this mean”** button with the full dictionary at any time. The ones that matter most:

* **Stop-loss** — the automatic exit that caps your loss on a trade.
* **Risk per trade** — the most one trade may lose. 0.25% of $95 is 24 cents.
* **Spread** — the gap between buy and sell price; wide spreads mean small trades are not worth it.
* **Paper / practice mode** — real prices, fake money.
* **Testnet** — Binance's practice copy of itself, with free coins.
* **minNotional** — the smallest order the exchange accepts ($5 on Binance). If your risk limit only allows less, the
  bot skips instead of oversizing.

---

## What the bot will never do

* Increase your risk to make an order fit an exchange minimum — it skips instead.
* Martingale, grid, or averaging into a loser.
* Ask for withdrawal permission, or store your keys anywhere but encrypted on your own server.
* Promise returns. Every backtest screen carries the warning, because it is true.

Trading involves a substantial risk of loss. Past performance is not indicative of future results.
