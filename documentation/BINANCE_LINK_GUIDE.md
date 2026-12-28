# Link your Binance account — the short, safe version

Fifteen minutes once, done properly. After that the app can place orders on your behalf — so the
whole point of this guide is to give it **the smallest permission that still works**.

> **Do this in order.** Step 1 (create the key correctly) is what keeps your money safe. Steps 2–4 are
> just typing and testing. If you skip Step 1's permission settings, stop and start again.

---

## Step 0 — Decide which account you are linking

| | Spot | Futures (USDT-M) |
| --- | --- | --- |
| What you own | Coins in your wallet | A contract, with leverage |
| Can short? | No — buy first, sell later | Yes |
| Where the stop lives | Binance OCO order (TP + SL together) | Exchange-side STOP_MARKET order |
| Risk to a beginner | Low: you cannot lose more than you put in | Higher: leverage and liquidation exist |
| Recommended now | **Yes — start here** | Only after Spot works and you have read Module 5 of the curriculum |

And decide **testnet or live**:

- **Testnet** = a copy of Binance with fake money and separate keys. Same interface, same API, no risk.
  Create keys at <https://testnet.binance.vision> (Spot) or <https://testnet.binancefuture.com> (Futures).
- **Live** = your real money. Do this only after a testnet run has behaved correctly for a few days.

---

## Step 1 — Create the API key (the part that matters)

1. Sign in to Binance → click your **profile icon** → **API Management**
   (direct link: <https://www.binance.com/en/my/settings/api-management>).
2. **Create API** → choose **System generated** → give it a name like `bomeki-read-trade`.
3. Complete the security check (email + authenticator code).
4. Binance shows the **API Key** and **Secret Key** once. Copy both now — the secret is never shown
   again. Paste them into a password manager, not into a chat or a note app.
5. Click **Edit restrictions** on the new key and set exactly this:

| Permission | Set it to | Why |
| --- | --- | --- |
| Enable Reading | **ON** | The app must see balances and orders to size trades and reconcile. |
| Enable Spot & Margin Trading | **ON** *(Spot)* | Required to place and cancel orders. |
| Enable Futures | **ON** *(Futures)* | Required to trade USDT-M futures. |
| **Enable Withdrawals** | **OFF — never turn this on** | No trading bot needs it. With this off, a stolen key cannot move your money out. |
| Enable Internal Transfer | **OFF** | Same reason: transfers are not trading. |
| Permits Universal Transfer | **OFF** | Same reason. |
| IP access restriction | **Restrict to trusted IPs** → your server's public IP | A key that only works from your machine is useless to anyone who leaks it. |

6. If you are running the app on a normal home computer with a changing IP, use Binance's
   **unrestricted IP** option *only* while testing, then restrict it once you know your server's IP.
   A cheap VPS with a fixed IP is the safer long-term home for this bot.

**Never share the secret.** Not with support, not with an AI assistant, not in a screenshot. If you
think it leaked: delete the key in API Management and make a new one. Deleting is instant and free.

---

## Step 2 — Paste it into the app

1. Open the dashboard (`http://localhost:3000`) and sign in with your app password.
2. **Set up** → **Binance** (Spot or Futures) → **Link**.
3. Tick **Use Binance testnet** if you are testing.
4. Paste the **API key** and **API secret** — no spaces, no quotes. They are encrypted on your server
   before being stored and are never sent back to the browser.
5. Press **Test these keys now**. This performs a real signed request to Binance: ping, exchange info,
   account read, and a check of whether the key can trade and whether it can withdraw.
6. If the test passes, press **Save and use this account**. If it fails, the message tells you exactly
   what to fix — see the table in Step 4.

**What you will see when it works** (Spot, testnet):

```
ok: true   venue: binance_spot   testnet: true
balance: 10,000.00 USDT   can_trade: true   withdrawal_permission: false
checks: ping ✓   exchange info ✓   account read ✓
```

`withdrawal_permission: false` is the line you want. If it says `true`, go back to Step 1 and turn
withdrawals off before you trade anything.

---

## Step 3 — First run, with the smallest possible exposure

1. Stay in **practice mode** and let the bot watch real Binance prices for a day. No orders go out;
   you are checking that its signals and prices look sane.
2. When you switch to live, set risk per trade to **0.25%** and the daily loss cap to **1%**. On a
   $100 account that is $0.25 and $1.00 — deliberately boring.
3. Place **one** trade and watch it end. Read the "Why it traded" log afterwards: did the entry,
   stop and target match what the card promised?
4. Only then raise the limit. Never raise risk to make a small balance "worth trading" — that is how
   small accounts die. If the account is too small for the minimum order size, the app will tell you
   and refuse rather than oversize the trade.

---

## Step 4 — When the test fails, read this table

| What the app says | What is actually wrong | The fix |
| --- | --- | --- |
| `HTTP 451` / "IP or region restricted" | Binance refuses this network entirely (some countries, and most cloud sandboxes) | Run the app on your own computer or a VPS in a supported region. No key setting can fix a 451. |
| `-2015` invalid key / IP / permissions | Key wrong, IP not whitelisted, or trading permission not enabled | Re-copy the key; add your server IP to the whitelist; enable Spot & Margin Trading (or Futures). |
| `-1022` signature error | The secret is wrong, or has a stray space/quote | Paste the secret again exactly. Generate a new key if you no longer have the secret. |
| `-1021` timestamp outside recvWindow | The server's clock is out of sync | Enable NTP time sync on the host, then test again. |
| `-2014` key format not recognised | You are mixing testnet and live keys | Testnet keys only work with the testnet toggle on, and vice versa. |
| Test passes but no trades happen | Normal. The filters reject most setups | Open the Activity log — it names the blocker (spread, daily cap, position slots, momentum conflict). |
| Orders rejected for size | Below the venue minimum (~$5 notional on Spot) | Add funds, or accept lower risk; the bot will not oversize to clear a minimum. |

Every failure is written to the **Activity log** and to the audit trail, with the exchange's own error
code, so you never have to guess what happened.

---

## Step 5 — How to unlink, and how to stop everything

- **Pause the bot:** header → *Pause the bot* — no new trades, open positions keep their stops.
- **Close everything:** header → *⋯ more* → *Close all trades*.
- **Stop everything now:** header → red *Stop everything* (emergency stop). Nothing new opens until
  you switch it off.
- **Unlink the account:** Set up → your account → **Remove**. Then delete the key in Binance's API
  Management page as well — the app storing fewer keys than you think is a good thing.

---

## The safety rules that matter more than any setting

1. **Withdrawals stay off. Always.** The only irreversible loss in crypto is a transfer out.
2. **Restrict the key to your IP** once you know it.
3. **Testnet first**, then a tiny live balance.
4. **One account, one key, one bot.** Do not share a key between tools; you will never untangle what
   placed an order.
5. **Keep the stop with the order.** Every trade this app opens carries its stop to the exchange, so
   the protection exists even if your computer sleeps.
6. **Never let anything — including an AI — talk you into turning off a limit "just for one trade".**

---

## Reference

- Binance API management: <https://www.binance.com/en/my/settings/api-management>
- Spot testnet keys: <https://testnet.binance.vision>
- Futures testnet: <https://testnet.binancefuture.com>
- Binance API error codes: <https://www.binance.com/en/support/faq/detail/ff8439f4d6d64a2fb1e0b0e3ff0c1b1b>
- Known limits of this integration: `documentation/LIMITATIONS.md` and `documentation/BROKER_SETUP.md`

*No key, no configuration and no guide can remove the risk of losing money. The purpose of all of the
above is that when a loss happens it is small, expected, and written down.*
