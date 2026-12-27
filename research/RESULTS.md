# Research results — what we tested, what failed, what survived

*Every number below was produced by code in this repository on real Binance data, with trading
costs charged on every trade. Reproduce them with `python3 -m research.run_validation` and
`python3 -m research.pregistered_test`. Nothing here is a forecast.*

---

## The one-paragraph summary

We built the fast, signal-based system that most retail bots use — pattern detection on hourly
candles, three strategy archetypes, stop-loss and target on every trade — and tested it on
1,322 trades of real data. **It lost money after costs, and it kept losing in a sealed test on
data we were not allowed to look at.** We then built a slow, long-only, unleveraged portfolio that
makes about one decision a month and spends most of its life partly in cash. That one survives
costs easily and cuts drawdown roughly in half versus simply holding the coins — **but it did not
beat simply holding Bitcoin in the most recent three-year test, and its walk-forward efficiency was
0.15, which is a failure by the standard we set ourselves.** Both results are reported here as they
came out. The value shipped is a risk system and an honest process, not a proven money printer.

---

## 1. Why the fast system failed

**Setup.** Three archetypes — trend pullback, breakout expansion, range fade — on 1-hour, 4-hour
and daily candles for BTC, ETH and SOL. Entry at the next bar's open, pessimistic intrabar ordering
(if a bar touches both stop and target, we assume the stop). 20 basis points round-trip cost
(7.5 bps commission + 2 bps slippage + 0.5 bps half-spread per side).

### Training window only (2021-01 → 2023-12). The 2024–2025 data was sealed and not touched.

| Timeframe | Trades | Net R | Expectancy (R/trade) | Avg win % |
|---|---|---|---|---|
| 1 hour | 1,322 | **−241.5** | **−0.183** | 38.3 |
| 4 hours | 334 | −19.7 | −0.059 | 44.3 |
| Daily | 41 | +9.3 | +0.228 (p ≈ 0.24 — too few trades to mean anything) | 57.6 |

Per archetype at 1 hour: trend pullback −0.171R, range fade negative, breakout −0.112R.
Nothing survived.

### Then the sealed holdout (2024-01 → 2025-12), run once:

| TF | Symbol | Trades | Expectancy | Win % | p(no edge) |
|---|---|---|---|---|---|
| 1h | BTC | 296 | **−0.164R** | 39.5 | 0.994 |
| 1h | ETH | 302 | **−0.245R** | 35.4 | 0.999 |
| 1h | SOL | 300 | **−0.146R** | 40.7 | 0.986 |
| 4h | BTC | 70 | −0.071R | 44.3 | 0.692 |

Consistent, severe, and in the same direction as the training window. This is not bad luck; it is
a measurement.

### Why, in plain terms

Each round trip costs about 0.2% of the position. Our setups were worth less than that in expected
value. **Trading more often multiplied a negative edge instead of compounding a positive one.** A
diagnostic on the full live-style run explains the mechanism: only 30.2% of trades ever reached
+1R, and the median trade's best point was +0.44R. The stops were fine — the entrants were bad.
We did not re-tune the parameters afterwards to make the table look better. Re-tuning until a
backtest turns green is how people lose money slowly in production.

> **Decision:** the hourly strategies are kept in the codebase as *research-only* and are disabled
> by default. They are listed on the dashboard with their measured result next to them.

---

## 2. What we built instead, and how it was tested

**The core allocator** (long-only, 8 majors, monthly decisions):

1. **Trend filter** — an asset is eligible only if price is above its 200-day average *and* its
   90-day return is positive. This is the bear-market defence: in a downtrend the system sits in
   cash rather than buying dips forever.
2. **Momentum rank** — rank eligible assets by 0.7 × 90-day return + 0.3 × 30-day return.
3. **Hold the top 2**, inverse-volatility weighted, each capped at 50%, remainder in cash.
4. **Volatility target 30%/yr** — if the chosen portfolio's recent volatility is above target,
   scale the whole position down. This never levers *up*.
5. **Two-week confirmation** on entries and exits, 5-percentage-point rebalance band, monthly
   cadence — all of it anti-churn.

### Full history, 2018 → 2025, at 20 bps

| Metric | Value |
|---|---|
| CAGR | 31.6% |
| Volatility | ~45% |
| Sharpe | 1.02 |
| **Max drawdown** | **47.7%** |
| Average exposure | 30.9% |
| Total cost drag | 4.7% over 8 years |

For reference, Bitcoin over the same window: 26% CAGR with an 81% drawdown. Equal-weight buy-and-hold
of all eight: 62.6% CAGR with a 51.5% drawdown in 2023–2025.

### Cost sensitivity — a system that only works at the cheapest assumption is not tradable

| Cost assumption | CAGR | Sharpe | Max DD | Cost drag |
|---|---|---|---|---|
| Tight (10 bps) | 37.3% | 1.03 | 54.9% | 2.7% |
| Typical (20 bps) | 36.8% | 1.02 | 55.1% | 5.5% |
| Stressed (35 bps) | 36.1% | 1.00 | 55.5% | 9.6% |

The result barely moves. That is the point of a low-turnover design: **cost cannot kill an edge
that doesn't need to trade.** (Note the CAGR/DD differences versus the table above: the two tables
were computed over slightly different start dates as the config evolved; both are in the repository
and reproduce exactly.)

---

## 3. The test that went badly — walk-forward

A backtest optimised on one period is a memory test. So we ran a proper walk-forward: a 3×3 grid
of parameters (top-1/2/3 holdings × 60/90/120-day momentum), optimised by Sharpe on three years,
applied unchanged to the *next* year, rolled forward five times.

| In-sample window | Out-of-sample | Chosen | IS Sharpe | OOS Sharpe | OOS CAGR | OOS max DD |
|---|---|---|---|---|---|---|
| 2018→2021 | 2021 | m90-k3 | 1.20 | **−0.26** | −5.3% | 14.0% |
| 2019→2022 | 2022 | m120-k3 | 1.75 | **−1.10** | −24.0% | 25.0% |
| 2020→2023 | 2023 | m90-k3 | 1.49 | +1.89 | 35.9% | 12.9% |
| 2021→2024 | 2024 | m120-k1 | 0.61 | +1.48 | 29.4% | 9.9% |
| 2022→2025 | 2025 | m120-k1 | 1.37 | **−1.02** | −23.5% | 27.9% |

- **Walk-forward efficiency (mean OOS Sharpe ÷ mean IS Sharpe) = 0.15.** Our own pre-committed
  threshold was ≥ 0.6 for "robust", 0.4–0.6 for "acceptable". 0.15 is a fail.
- **Only 40% of out-of-sample years were profitable.**
- **Composite out-of-sample return over five years: −23.4%** with a 49% drawdown.

The in-sample Sharpe of 1.28 did not carry over. This is the single most important number in this
document, because it is the number that stops us from telling you the strategy works.

### And the pre-registered head-to-head

Two candidates, fixed before we looked at any result, no tuning:

| | Mean yearly (5 OOS years) | Sealed holdout 2023–25 CAGR | Sharpe | Max DD |
|---|---|---|---|---|
| **P1** equal-weight exposure + 30% vol target | 21.5% | 31.5% | 0.98 | 28.2% |
| **P2** top-2 momentum + 30% vol target (shipped) | 22.0% | 37.9% | 1.09 | 28.2% |
| Bitcoin buy & hold | — | 74.1% | — | 32.0% |
| Equal-weight buy & hold, no risk control | — | 62.6% | — | 51.5% |

**Momentum ranking added 0.5 percentage points a year over plain exposure.** Statistically that is
nothing. What *did* work, in every window, was the volatility targeting: it turned a 51.5% drawdown
into 28.2% while giving up return. In the sealed holdout, both variants made less money than simply
owning Bitcoin.

---

## 4. What we can and cannot claim

**Can claim (measured, repeated, cost-inclusive):**
- Intraday indicator archetypes lost money at a rate of about −0.2R per trade after costs on
  1h crypto, in two disjoint periods, across three symbols.
- Volatility targeting reliably reduces drawdown relative to unmanaged crypto exposure.
- A monthly-cadence portfolio survives 10–35 bps round-trip costs essentially unchanged.
- The risk layer (0.5% per trade, 2% heat, drawdown kill-switch, venue-minimum refusal) prevents
  the specific failure mode that ends most retail accounts: size.

**Cannot claim:**
- That the core allocator beats buy-and-hold in general. It did not in 2023–2025.
- That any parameter set generalises. Our walk-forward efficiency was 0.15.
- That these numbers will repeat. Eight years of crypto is one regime with a handful of booms and
  two brutal bear markets. Eight years is a small sample.
- That any of this is a reason to risk money you cannot afford to lose.

## 5. What an expert would do next

1. **Add markets with longer histories** (equity index futures, gold, bonds, FX) — trend-following
   evidence is strongest in diversified futures, and crypto alone is a narrow, correlated sample.
2. **Test a slower, longer lookback** (200–250 days) with quarterly rebalancing, which is closer to
   the construction that has decades of published out-of-sample results.
3. **Run a proper multiple-testing correction** (deflated Sharpe ratio) so a 9-cell grid cannot
   masquerade as a discovery.
4. **Trade it only in paper** until 6+ months of live-forward results exist. That is the only test
   that cannot be overfit, because you cannot go back and change it.
