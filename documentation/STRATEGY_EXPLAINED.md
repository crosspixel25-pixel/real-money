# How this trading system works — explained for a beginner

You do not need to know anything about trading to read this. Every term is explained the first
time it appears, and there is a glossary at the end.

If you only read one section, read **"What this system will and will not do"**.

---

## 1. The short version

Most trading bots sold to beginners work like this: watch a chart every few minutes, spot a pattern,
buy, place a stop-loss, hope. It sounds clever. We built that, tested it on real prices with real
costs, and **it lost money** — about 20 cents for every dollar it risked, over 1,300 trades.

So we rebuilt the system around a much less exciting idea:

> Hold a small number of large, liquid cryptocurrencies **only while they are going up**, size the
> position so a bad month cannot ruin you, and **do nothing** the rest of the time.

That is the "core" strategy. It makes about **one decision a month**. It spent a large part of
2022 sitting in cash while the market fell 65%. That is not a bug — it is the entire strategy.

What we can prove it does: it survives trading costs, and it cuts the worst drawdown roughly in
half compared with just holding the coins. What we cannot prove: that it beats simply buying
Bitcoin. In the most recent three-year test, it did not.

---

## 2. Three ideas that decide whether any strategy works

Everything in this repository follows from these three ideas. They are worth more than any
indicator.

### Idea 1 — Entry quality decides whether an edge exists at all

An **edge** is a small statistical advantage, not a prediction. If you win 45% of the time but your
wins are twice the size of your losses, you have an edge. If you win 60% of the time but your losses
are three times bigger, you do not.

We measured our hourly strategies the honest way: **expectancy in R**.

- **R** is one unit of risk. If you risk $5 on a trade and make $10, you made **+2R**. If the
  stop-loss hits, you made **−1R**.
- Expectancy is the average R per trade. Positive means the strategy makes money over many trades;
  negative means it loses no matter how you size it.

The hourly strategies scored **−0.183R**. Every trade, on average, lost about a fifth of what was
risked. A strategy like that cannot be rescued by a better stop-loss, a cleverer indicator, or
bigger position sizes. More trading just lost money faster.

### Idea 2 — The cost model decides whether it survives

Every trade pays a toll: the exchange's **commission**, the **spread** (the gap between the price
you can buy at and the price you can sell at), and **slippage** (the small difference between the
price you saw and the price you got).

We charge **20 basis points round trip** (0.20%) on every trade in every backtest. That is realistic
for a retail crypto account. Our hourly setups were worth less than the toll. **A strategy that
makes 0.1% per trade and costs 0.2% per trade is a machine that converts your money into the
exchange's money.**

This is why the system we ship trades rarely. Monthly decisions mean the toll is paid about twelve
times a year instead of a thousand.

### Idea 3 — Position sizing decides whether you live long enough to collect

You can have a real edge and still go broke, if a bad streak takes you out first. Sizing rules in
the shipped system:

| Rule | Value | Why |
|---|---|---|
| Risk per trade | 0.5% of equity | Ten losses in a row costs 5%, not your account |
| Total portfolio heat | 2% | No pile-up of correlated risk |
| Daily loss limit | 2% | The day stops before the day ruins you |
| Max drawdown stop | 10% | Trading halts and waits; it does not "trade back" the loss |
| Leverage | none | Spot only, long only |
| Venue minimum | never raise risk to fit it | If the correct size is below the exchange's $5 minimum, the trade is **skipped** |

That last row matters more than beginners expect. Plenty of people blow up small accounts because
the platform rounded their trade *up* to the minimum size. Ours refuses and tells you why.

---

## 3. What the system actually does, step by step

Once a month (the first trading day available), for each of eight large coins — BTC, ETH, SOL, BNB,
XRP, ADA, DOGE, LINK — the system asks three questions in order.

### Question 1: Is this coin in an uptrend?

Two checks, both must pass:

- Is today's price **above its 200-day average**? The 200-day average is the average closing price
  of the last 200 days. It is a slow, boring line, and being above it means the long-term direction
  is up rather than down.
- Is the **90-day return positive**? Has the coin actually made money over the last three months?

If either answer is no, the coin is **not eligible**. It does not get bought, no matter how cheap it
looks. This single rule is what keeps the system out of bear markets.

### Question 2: Which eligible coins are strongest?

Rank by a blend: **70% weight on the 90-day return, 30% on the 30-day return**. The blend matters
because the 30-day number reacts fast, and the 90-day number avoids chasing a single good week.

**Hold the best two.** Not eight. Concentrating in the strongest names is what gives the system
something to earn; holding everything just gives you the market average with extra steps.

### Question 3: How much of each?

- Weight each of the two by **inverse volatility** — the calmer coin gets more money than the wild
  one, so both contribute similar risk. Volatility is simply how much the price swings; a coin that
  moves 8% a day is twice as risky as one that moves 4%.
- Cap each at **50%** so a single coin can never be the whole portfolio.
- Anything not invested sits in **cash (USDT)**. Cash is a position. In a bear market the correct
  portfolio is often 100% cash, and the system will say so.
- Finally, **volatility target**: if the two coins you picked are unusually wild right now, the
  system scales the whole position down until the expected swing is about 30% a year. It never
  scales *up* — it can only make you smaller, never borrow.

Then it checks for churn: if the new target differs from what you already hold by less than five
percentage points, **it does nothing**. And a coin only enters after two consecutive monthly checks
agree, and only leaves after two disagree. Both rules exist because the most expensive thing a slow
system can do is panic.

There is **no stop-loss on each position**. This surprises people. In a system that decides once a
month, a tight stop would simply convert normal volatility into guaranteed losses — you would be
sold out at the bottom of a wobbly week and re-buy higher. **The trend filter is the exit**: when a
coin stops passing Question 1, it is sold.

---

## 4. What the tests showed (including the bad parts)

All of this is on real Binance daily data, 2018 to 2025, with costs on every trade.
The full detail is in [`research/RESULTS.md`](../research/RESULTS.md).

### The fast system

| | Result |
|---|---|
| 1-hour candles, 2021–2023 | 1,322 trades, **−0.183R per trade**, −241.5R total |
| Sealed test on 2024–2025 (never looked at while building) | BTC **−0.164R**, ETH **−0.245R**, SOL **−0.146R** |

Two separate periods, three coins, same answer. The strategy was bad, not unlucky. We retired it.

### The core system

| Test | Result |
|---|---|
| 2018–2025 full history | 31.6% a year, Sharpe 1.02, **worst drop 47.7%** |
| Cost stress (10 → 35 bps) | Sharpe 1.03 → 1.00 — barely moves |
| **Walk-forward test** | **efficiency 0.15 (we required ≥ 0.6). Failed.** Only 40% of years profitable |
| Sealed test 2023–2025 | 15.5% a year while Bitcoin made 74% a year — **it lost to just holding Bitcoin** |
| Head-to-head vs plain exposure | momentum ranking added **0.5 percentage points a year** — nothing |
| Drawdown control | 51.5% drawdown → **28.2%** — this part worked consistently |

Read that table again. **The honest conclusion is that the risk layer is the proven part, not the
signal.** The momentum ranking did not beat plain equal-weight exposure in any meaningful way.
What reliably improved was the *shape* of the ride: less violent, less likely to force you to give
up at the worst moment.

Why ship it then? Because "makes less money than Bitcoin with half the drawdown" is a legitimate
and useful product — if it is described accurately. What is *not* legitimate is showing someone the
2018–2025 backtest and implying it repeats.

### What we will not do to make the numbers look better

- Re-tune parameters until the backtest turns green. (This is called **overfitting**: you fit the
  rules to the past, and the past does not come back.)
- Report a backtest from the period we chose our parameters on, as if it were out-of-sample.
- Present an in-sample number without the walk-forward result next to it.
- Remove costs, or assume we always got the best price of the bar.
- Quote a 41-trade result as evidence of anything. Small samples are noise.

---

## 5. How to use the app

| Screen | What it is for |
|---|---|
| **Home** | One sentence about what the bot is doing right now, and its mode (paper or live) |
| **Set up** | Link an account. Start with the built-in practice account or Binance testnet |
| **Strategy** (new) | The core allocator: what it wants to hold, why for each coin, and its full evidence — failures included |
| **Markets** | Everything the scanner can see |
| **Trades** | Signals, including rejected ones and the reason |
| **Results** | Performance of the paper account |
| **Test ideas** | Backtest a rule on history before trusting it |
| **Settings** | Risk limits, kill switches, live authorization |

On the **Strategy** screen every coin gets one plain sentence, for example:

> `BTCUSDT: price below its 200-day average (−18.1%), 90-day return −27.3% — at least one trend
> check fails, so it is not eligible to buy.`

You should never have to guess why the system did something. If you cannot explain a decision in a
sentence, the system is too complicated.

### Your first week, in order

1. Use the **practice account**. It trades real prices with fake money.
2. Watch it go through a full monthly decision. One cycle is not enough to judge anything.
3. Read the **Strategy** screen, including the evidence panel. Get comfortable with the fact that
   the honest numbers include losses.
4. Only then consider a testnet key with **withdrawals disabled**. Live trading requires typing an
   authorization phrase and is off by default.
5. Never fund an account with money you would need in the next year.

---

## 6. What this system will and will not do

**Will:**
- Keep you out of falling markets most of the time.
- Keep position size small enough that a bad streak is survivable.
- Skip trades that would break a rule instead of breaking the rule.
- Tell you the truth about its own test results, including the failed ones.
- Run all night without you watching.

**Will not:**
- Make you rich. Nothing here does that.
- Beat buy-and-hold in every period. It demonstrably did not in 2023–2025.
- Predict anything. It reacts to prices that already happened.
- Recover losses by doubling up. No martingale, no grid, no averaging down — those strategies work
  beautifully until the day they delete the account.
- Withdraw money. The API keys it uses should have withdrawals disabled, always.

**The single most likely way to lose money with this system** is not a bug: it is you overriding it
in a bad week, or sizing up because a backtest looked good. The risk limits exist because that
impulse is universal.

---

## 7. Glossary

| Term | Meaning |
|---|---|
| **R** | One unit of risk. Risk $5, make $10 → +2R. Stop hits → −1R. |
| **Expectancy** | Average R per trade. The only honest way to judge a strategy. |
| **Edge** | A small statistical advantage that survives costs. Not a prediction. |
| **Basis point (bps)** | One hundredth of a percent. 20 bps = 0.20%. |
| **Round trip** | Buy and sell. You pay the toll twice per completed trade. |
| **Spread** | Gap between buy and sell price. Part of your cost. |
| **Slippage** | Getting a slightly worse price than you saw. |
| **Volatility** | How much the price swings. More volatility = more risk per dollar. |
| **Volatility target** | Scaling position size so expected swings stay near a chosen level. |
| **Drawdown** | Fall from the highest point of your account. 50% drawdown means you halved. |
| **Sharpe ratio** | Return divided by risk taken. Around 1.0 is respectable; above 2 is rare. |
| **Walk-forward** | Optimise on old data, test unchanged on the next period, repeat. The closest thing to honesty in backtesting. |
| **Walk-forward efficiency** | Out-of-sample result ÷ in-sample result. Below 0.3 means the backtest was a fantasy. |
| **In-sample / out-of-sample** | Data used to build vs data kept sealed for testing. |
| **Overfitting** | Fitting rules to the past so precisely that they fail in the future. |
| **Look-ahead bias** | Accidentally using tomorrow's price today. Makes any backtest look brilliant. |
| **Momentum** | The tendency of recent winners to keep winning, briefly. |
| **Trend filter** | A slow rule that says "only buy in an uptrend". |
| **Inverse volatility** | Giving calmer assets larger weights so each contributes equal risk. |
| **Rebalance** | Adjusting the portfolio back to its target weights. |
| **Hysteresis** | Requiring a change to persist before acting, to avoid whipsaw. |
| **Whipsaw** | Getting bought and sold repeatedly by noise. |
| **Spot vs futures** | Spot = you own the coin. Futures = a leveraged bet on it. This system uses spot. |
| **Leverage** | Borrowing to trade bigger. Multiplies gains and losses equally. Not used here. |
| **Paper trading** | Real prices, fake money. |
| **Testnet** | An exchange's practice copy. |
| **Kill switch** | A rule that stops trading automatically. |
| **Sealed holdout** | A period of data never looked at during development, used exactly once. |

---

## 8. Where the code lives

| Path | What it does |
|---|---|
| `trading_engine/core_system.py` | The allocator, its plain-language reasons, the frozen evidence |
| `trading_engine/portfolio_momentum.py` | The maths: eligibility, ranking, weights, vol target, backtest |
| `trading_engine/core_execution.py` | Turning the target into orders on a real broker, refusing sub-minimum trades |
| `trading_engine/risk_engine.py` | Position sizing and the hard blocks |
| `trading_engine/costs.py` | The cost model used in every test |
| `trading_engine/evaluation.py` | Expectancy, SQN, bootstrap p-value, Monte-Carlo drawdown |
| `trading_engine/strategies_v2.py` | The retired archetypes, kept for research |
| `research/run_validation.py` | Walk-forward, cost sensitivity, sealed holdout |
| `research/pregistered_test.py` | The beta-vs-timing head-to-head |
| `research/RESULTS.md` | Every number, including the failures |

*Nothing in this document is financial advice. It is a description of what the software does and
what happened when we tested it.*
