# Scheduled-event blackout (news guard)

A stop-loss protects you from being **wrong**. Nothing protects you from being **in the market at the
wrong second** — a rate decision or an NFP print can move 100+ pips inside one candle and jump clean
through your stop. The only defence is not being in that trade.

This module does exactly one thing: **new entries are paused around the events you declare.** Exits
are never blocked — you can always close a position.

---

## The honesty rule

The app does **not** invent event times, and it does not quietly assume the world is calm. Until you
give it a calendar it reports:

> *"Scheduled news is not being checked — no calendar is loaded."*

That sentence appears on the dashboard, in `GET /api/news`, and in the research brief on every trade
card. It is deliberately uncomfortable: an unchecked risk you can see is better than a checked box
you cannot trust.

---

## Turning it on (2 minutes)

1. Copy the template:

```bash
cp config/events.example.json config/events.json
```

2. Replace the example rows with real times from a calendar you trust (your broker's calendar, the
   Fed/ECB/BLS pages, or an economic-calendar site). Format:

```json
{
  "events": [
    {"at": "2027-01-08T13:30:00Z", "name": "US Non-Farm Payrolls", "impact": "high",
     "currencies": ["USD"]},
    {"at": "2027-01-15T07:00:00Z", "name": "UK GDP", "impact": "medium", "currencies": ["GBP"]},
    {"at": "2027-01-09T15:00:00Z", "name": "Gold auction", "impact": "high", "symbols": ["XAUUSD"]}
  ]
}
```

3. Save the file. The guard reloads it automatically (no restart) the next time it is read.

### Field rules

| Field | Required | Meaning |
| --- | --- | --- |
| `at` | **yes** | ISO-8601 **with a timezone**: `2027-01-08T13:30:00Z` or `2027-01-08T15:30:00+02:00`. A time with no timezone is **rejected and reported** — a local time is a guess, and a guess about event times is worse than no guard. |
| `name` | no | Shown in the banner and in rejection reasons. |
| `impact` | no | `high` (default) / `medium` / `low`. Only `high` blocks unless you widen it. |
| `currencies` | no | Scopes the event: `EURUSD` matches `EUR` or `USD`; `BTCUSDT` matches `USDT`; `XAUUSD` matches `XAU` or `USD`. |
| `symbols` | no | Scopes to exact instruments. If present it wins: the event applies to those symbols **only**. |

An event row with neither `currencies` nor `symbols` blocks **everything** — it has no scope, so the
guard assumes the worst.

---

## What it looks like when it fires

- **Dashboard:** a red line — *"Event blackout: FOMC rate decision. New entries are paused — open
  trades keep their stops and can still be closed."*
- **Proposal:** the symbol is skipped and the reason appears in the rejection list, in words:
  *"FOMC is scheduled in 12 minutes — new entries are paused (30 min before and 30 min after a
  high-impact event)."*
- **Research brief:** the "Scheduled news" row stops saying *not checked* and starts grading:
  ✓ clear calendar, ✕ inside the blackout window.
- **Confirm button:** a trade proposed before the event cannot be confirmed through the blackout —
  the same gate runs at execution time, not just during the search.

---

## Window width

Default: **30 minutes before and 30 minutes after** a high-impact event. Change it in
`GET/PUT /api/news/window`:

```bash
curl -X PUT localhost:8000/api/news/window \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"before_min": 45, "after_min": 60}'
```

Wider is safer for a slow strategy, but every minute of blackout is a minute you cannot trade — pick
deliberately, and write down why.

---

## Endpoints

| Endpoint | What it returns |
| --- | --- |
| `GET /api/news` | `configured`, `events_loaded`, `bad_rows`, `in_blackout`, `blocking`, `next`, `upcoming`, `window_minutes`, `note` |
| `PUT /api/news/window` | sets the before/after window (audited) |
| `GET /api/news/template` | the exact file to copy, with an example |

---

## Known limits — read these

1. **This is not a feed.** Someone has to keep `config/events.json` current. A stale calendar is a
   false sense of safety; refresh it weekly, or automate it from a calendar API you trust.
2. **Time zones are your job.** The guard refuses times without a zone rather than shifting them.
3. **It cannot see unscheduled news** — a headline, a tweet, an exchange outage, a liquidation
   cascade. Those show up as gaps and slippage, not as calendar rows.
4. **It never blocks exits**, by design. If you are in a trade when an event lands, the stop is still
   your protection.
5. **The sandbox cannot test the calendar against real market data** — the logic is unit-tested
   (`tests/test_news_and_export.py`), the event times are yours.

*The purpose is not to avoid volatility. It is to stop paying for volatility you did not choose.*
