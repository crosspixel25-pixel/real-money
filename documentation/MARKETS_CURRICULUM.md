# Learn the markets like a desk, not like a gambler

A working curriculum for the person who owns this bot. Written the way a broker-dealer trains its
own people: **market structure first, risk second, signals last.** Someone at a firm like Lion Street
— an independent-advisor network wrapped around a broker-dealer — is not paid to predict; they are
paid to execute client intentions correctly, disclose what they cannot know, and keep the firm out of
ruin. That is the standard this document holds you to.

Read one module per sitting. Each ends with **what to click in BOMEKI**, so the idea lands on the
screen in front of you instead of floating in theory.

---

## Module 1 — What a market actually is

A price is not a fact about value. It is the last trade two people agreed to, and it is only valid
for the size and moment it traded. Everything else — your chart, your indicator, your "support
level" — is a summary of past agreements.

**The order book.** At any instant there are resting bids (people willing to buy lower) and asks
(people willing to sell higher). The gap between the best of each is the **spread**, and it exists
because someone is taking risk to stand there. Market makers earn the spread by being paid to hold
inventory they would rather not hold. When you cross the spread, you are paying them for immediacy.
That is the first honest cost in trading, and it never goes away.

**Who is on the other side.** Four groups, roughly: hedgers (commercials moving real exposure),
market makers (earning spread and rebates), informed traders (with an edge you may not have), and
everyone else (liquidity, often wrong at the extremes). Your edge exists only if you know which group
you are and why they would take your trade.

**Liquidity is state-dependent.** It withdraws exactly when you need it. A market that quotes 1 pip
at 10:00 will quote 15 at 14:30 on a rate decision. This is why every stop-loss is an *instruction*,
never a guarantee — the fill is whatever the book gives you.

**Agency vs principal.** An agency broker routes your order and earns commission; a principal dealer
takes the other side and earns the spread. Both are legitimate, both are conflicts of interest that
must be disclosed. When you read "zero commission", the cost moved into the spread or the swap rate.
It always moves somewhere.

> **What to click in BOMEKI:** Markets → open one symbol. The spread, the ATR and the session are
> the three numbers that decide whether the cost of acting is acceptable. The research brief on every
> proposal starts with exactly this check.

---

## Module 2 — Market structure and how an order becomes a fill

**Order types you must actually understand**

| Order | What it does | When it hurts you |
| --- | --- | --- |
| Market | Fills now at whatever the book gives | Thin hours, news: slippage is unbounded |
| Limit | Fills at your price or better, or not at all | You may not get filled on the move you predicted |
| Stop | Becomes a market order when a level trades | Gaps jump your level; fills are worse than the stop |
| Stop-limit | Becomes a *limit* at the stop price | In a fast market it simply does not fill — no stop at all |
| Take-profit | Rests as a limit on the other side | Rests where everyone else's does; often missed by a tick |

**Time in force.** DAY, GTC, IOC, FOK. IOC/FOK matter on illiquid instruments: they stop an order
from resting invisibly for hours.

**Venues differ.** Spot FX is decentralised (an interbank tier plus ECNs); equities are fragmented
across exchanges and dark pools; crypto is per-exchange, so the same coin has different prices on
different books; CFDs are a contract with your broker, not ownership of anything.

**Why instrument choice changes the risk.** A CFD on an index can be closed 23 hours a day but pays
overnight financing; a futures contract is exchange-cleared with defined margin and roll dates; spot
crypto has no financing but carries custody risk (exchange failure is a real, total-loss risk that no
chart shows). Same "Gold up", three different products, three different failure modes.

> **What to click in BOMEKI:** Accounts → the venue hub. Every venue states whether it is practice or
> live, long-only or both, and what the broker actually exposes. Nothing can reach a live venue until
> you type the authorization phrase — that friction is deliberate.

---

## Module 3 — What actually moves each asset class

**Foreign exchange.** Currencies are relative prices of two monetary policies. The dominant drivers
are interest-rate differentials (and their *expected* path), inflation surprises, central-bank
speech, and the global risk cycle (USD strengthens in stress). Carry — being paid to hold the higher
yielding currency — is a real return until it unwinds violently. Retail FX is mostly CFD: leverage up
to 30:1 in Europe, far more offshore, and the broker is your counterparty.

**Equities and indices.** A share is a claim on future cash flows discounted at a rate. Two levers
matter: earnings expectations and the discount rate. Indices are weighted baskets, so a handful of
mega-caps can drag the whole thing while the average stock falls — that divergence is information.

**Commodities.** Gold is a real-yield and currency-credibility hedge; oil is inventories, OPEC+
policy and geopolitics. Storage and transport costs make the futures curve (contango/backwardation)
part of the trade, not a footnote.

**Crypto.** Supply schedules are written in code, but demand runs on liquidity cycles and leverage.
Perpetual funding rates are the honest sentiment gauge: positive funding means longs are paying to
stay long. Exchange counterparty risk has already produced total losses in this industry once.

**The macro frame that ties it together.** Growth, inflation, liquidity, and the policy response.
Watch: policy rates and the 2-year yield, the yield curve's shape, headline vs core inflation, labour
data, and the dollar index. Then remember the humility clause — **markets price expectations, not
facts.** A "good" number with a worse-than-feared revision can be bearish.

> **What to click in BOMEKI:** the Strategy tab's evidence panel shows where this system found an
> edge and where it did not — including the asset classes and timeframes that failed.

---

## Module 4 — Reading price without fooling yourself

**Trend, range, regime.** Trend-following works when trends persist; mean-reversion works when they
do not. Neither is "true" — they are conditional. A system that does not know which regime it is in is
a coin-flip with extra steps.

**Support and resistance are real for a mechanical reason.** Stop clusters, option strikes, and
round numbers create resting orders. Price reacts because orders are there, not because a line was
drawn. This is why "the level" is an area and why a sweep through it is so common.

**Volatility is not direction.** ATR tells you how far price travels, not where. It sets your stop
distance, your position size, and whether a target is reachable inside your holding time.

**Timeframes.** A 1-minute chart is mostly noise plus microstructure; a daily chart is mostly
narrative. Confluence across two timeframes is the cheapest real filter available.

**What indicators actually are.** Moving averages are lagged sums; RSI is a normalised recent-move
ratio bounded 0–100; MACD is a difference of two averages; Bollinger bands are a volatility envelope.
None of them know anything you did not put in. They are compression of price, useful for consistency,
not oracles.

> **What to click in BOMEKI:** any proposal's **"Why this one"** list. Those are the raw conditions
> that had to be true at once; if you cannot explain them to another person, do not press the button.

---

## Module 5 — Risk is the product, not the accessory

The single most important consequence of the research in this repo: **entry quality barely survived
costs; risk sizing is what survived everything.** That is not a disappointment, it is the industry's
actual finding.

**R multiples.** Define 1R as what you lose if the stop is hit. Everything becomes comparable: a
2R win is a win of two risk units, whatever the instrument. Your account grows by the *sum of R*, not
by being right.

**Expectancy.** `expectancy = (win% × avg win) − (loss% × avg loss)`, in R. A system winning 40% at
2.5R beats one winning 70% at 0.3R. This is why "accuracy" is the wrong goal — and why a bot
optimising for "mostly exact trades" is optimising for the wrong number.

**Position sizing.** `size = (equity × risk% ) / stop distance`. Not "how much can I afford" — that
question is how accounts die. The stop decides the size, never the reverse.

**Drawdown math.** Lose 50% and you need +100% to get back. This asymmetry is why risk per trade and
daily loss caps matter more than signal quality.

**Correlation and heat.** Four long USD positions are one bet with four names. Portfolio heat — the
sum of open risk — is the true exposure, and it is why this system caps both total heat and
per-correlation-bucket exposure.

**The stop is information.** Placing it where the idea is proven wrong (not where it is comfortable)
is the entire discipline. If your stop distance is too wide, cut size; never widen the stop.

> **What to click in BOMEKI:** Settings → Risk limits. Set risk per trade, daily loss cap, position
> slots, and max drawdown; then watch the Overview's "money at risk per trade" line. That number is
> the honest cost of being wrong once.

---

## Module 6 — Execution quality, and why backtests lie

**Costs are a first-class input.** Round-trip cost = spread when you enter + spread when you exit +
commission + slippage + (for held positions) financing/swap. A 20 bps assumption is realistic for
liquid majors and generous for small caps. Test at 10, 20 and 35 bps: if profitability only exists at
10, you have no edge, you have a cost assumption.

**Five ways a backtest lies.** Look-ahead (using a bar's close to trade that bar), survivorship
(delisted names vanish), overfitting (enough parameter tries will always fit history), multiple
testing (a "significant" result from 200 attempts is noise), and friction-free fills (no spread, no
slippage, no partial fills, no outages).

**The professional sequence** — and the one this repo followed:

1. Write the hypothesis in words, before looking at results.
2. Fix the rules; no re-tuning after seeing the equity curve.
3. Split: train → walk-forward → **sealed holdout touched once**.
4. Stress costs and slippage.
5. Compare against the dumbest benchmark available: buy and hold.
6. Report what failed. A result that only reports successes is marketing.

> **What to click in BOMEKI:** Strategy → evidence. Walk-forward efficiency, holdout results and
> cost sensitivity are printed with their plain-language meaning, including the verdicts that say
> "this did not work".

---

## Module 7 — How the financial industry is actually organised

Knowing who is who protects you from being sold the wrong thing.

- **Broker-dealer.** A firm that can both execute client orders (broker) and trade for its own book
  (dealer). In the US it registers with the SEC and is a FINRA member. Lion Street's model —
  broker-dealer infrastructure wrapped around independent advisors — exists so small advisory
  practices can be supervised, compliant and insured without building a firm from scratch.
- **Registered Investment Adviser (RIA).** Advises for a fee, owes fiduciary duty. Different duties
  than a broker-dealer, and the difference is legal, not cosmetic.
- **FCM / futures commission merchant.** Holds and clears futures client accounts.
- **Liquidity provider / prime broker.** Where institutional pricing and financing come from.
- **Market maker.** Obliged (on many venues) to quote continuously, earns the spread, hedges inventory.

**What a professional desk does before a trade:** confirm the client's instruction and suitability,
check available margin and existing exposure, check the venue is open and the instrument is tradable,
check for scheduled events, size to the risk budget, attach protective orders, log everything for
audit, and report best execution. Notice how little of that is prediction.

**Rules that exist in the real world.** Leverage caps on retail CFDs (30:1 majors in the EU/UK),
negative-balance protection, KYC/AML identity checks, restricted instruments, best-execution reporting
and record retention. If a venue offers none of these, that is the risk, not the convenience.

**Taxes are part of your return.** Spread-betting, CFDs, futures and spot crypto are taxed
differently in most jurisdictions, and frequent trading usually converts to income rather than capital
gains. Ask an accountant in your own country — no bot can answer that for you.

---

## Module 8 — A daily routine (this is what "expert" looks like in practice)

**Before the session (10 minutes).** Check the economic calendar for high-impact events inside your
holding window; note whether the market is in a trending or ranging regime on the daily; check the
overnight range and where the session opens; confirm risk settings are what you think they are.

**During (this is where discipline is tested).** Size from the stop. Take the setups the rules
define, not the ones that feel good. Leave the screen when there is nothing to do — overtrading is the
most expensive hobby in finance. Respect the daily loss cap as if it were a physical wall, because the
version of you that wants to "make it back" is the version that loses the account.

**After (5 minutes).** Log the trade *before* you know the result: what you saw, why you took it, what
would have told you it was wrong. Then review weekly: hit rate, average R, biggest mistake, whether
any rule was bent. A journal is the only tool that improves decisions rather than decorating them.

> **What to click in BOMEKI:** Overview → Today's activity and Activity log. The log is the audit
> trail: what the bot saw, what it rejected, and why. Rejections are the most educational rows on the
> whole dashboard.

---

## Module 9 — Where you go next

**Free data and reading.** Central bank sites (Fed, ECB, BoE) for statements and minutes; FRED for
rates, inflation and the yield curve; the CFTC's Commitments of Traders for positioning; exchange
documentation for contract specs; BIS and IMF material for the plumbing. Books, in order of
usefulness for a systematic trader: *Trading and Exchanges* (Harris) on structure, *Advances in
Financial Machine Learning* (López de Prado) on research hygiene, *Fooled by Randomness* (Taleb) on
luck, *Thinking in Bets* (Duke) on decision quality under uncertainty, *The Man Who Solved the Market*
(Zuckerman) for how a real quant shop works.

**The five questions to ask any strategy, including this bot.** What is the hypothesis in one
sentence? What has to be true for it to work? What would make it stop working? How does it fail —
slowly or all at once? What is the worst realistic 12 months?

**Honest expectation setting.** Most retail trading loses money after costs; the studies are
consistent on this. The defensible aim of a tool like this is not to beat the market with clever
entries, it is to *survive* the market with disciplined sizing and to make every decision auditable.
That is what the risk layer in this repo is worth — and it is worth more than any indicator.

---

## Glossary (plain-language)

**Ask / bid** — lowest price someone will sell at / highest someone will buy at. **Spread** — the gap;
your first cost. **Slippage** — the difference between the price you wanted and the price you got.
**Liquidity** — how much you can trade without moving the price. **ATR** — average distance price
travels in a bar; the volatility unit used for stops. **R** — one unit of risk (your stop distance ×
size). **Expectancy** — average R per trade. **Drawdown** — fall from an equity peak. **Heat** — total
open risk. **Correlation** — how similarly two positions move; four correlated longs are one bet.
**Leverage** — borrowed exposure; it multiplies both outcomes. **Margin call** — your broker closing
positions because equity fell below requirement. **Swap/financing** — the cost of holding overnight.
**Gap** — price jumping between bars, straight through stops. **Regime** — the market's current
behaviour mode (trending, ranging, stressed). **Best execution** — a regulatory duty to get the client
the best available outcome, not merely a fill. **Holdout** — data you are not allowed to look at until
the strategy is finished. **Walk-forward** — repeated out-of-sample testing across rolling windows.

---

*Nothing in this document is investment advice, and no part of it can remove the risk of loss. It is
the vocabulary and the discipline that make your own decisions legible — to you, later, when you
review them.*
