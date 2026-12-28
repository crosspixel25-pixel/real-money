# What this bot actually learns — and what it does not

You asked: *"What exactly are you training? — AI bot that learns to trade automatically."*

The honest answer, because it decides whether you should give this thing money: **there is no model
being trained here.** There is no TensorFlow or PyTorch graph, no neural network, no reinforcement-learning
agent, and no gradient descent running overnight. What exists is a rule-based system with a small
statistical quality filter on top, and that filter was measured and it **lost money: −0.18R per trade**.
It is kept, switchable, and reported — not hidden — because you asked for evidence over assurance.

If you want a trained model, this document also says exactly where it would slot in and what would have
to be true first. That is the useful part.

---

## The seven areas you listed, against the code that exists

| Your area | What is here | Where | Honest status |
| --- | --- | --- | --- |
| **Market analysis** — candlesticks, trends, support/resistance | Swing detection, trend structure (HH/HL/LH/LL), S/R clusters by touch count, candle patterns | `analysis/structure.py`, `trading_engine/indicators.py::candlestick_patterns` | Real and unit-tested |
| **Technical indicators** — RSI, MACD, EMA, VWAP, Bollinger | All five, plus SMA, ATR, ADX, stochastic, Ichimoku, Fibonacci, OBV | `trading_engine/indicators.py` | Real; boundaries defined, no look-ahead |
| **Market structure** — liquidity, order blocks, breakouts | BOS vs CHoCH, order blocks, fair value gaps, liquidity sweeps, breakout logic | `analysis/structure.py`, `indicators.py::breakout` | Geometry only; motive is refused |
| **Quantitative analysis** — probability, statistics, volatility | Permutation test, bootstrap CI, probabilistic Sharpe, drawdown series, ATR-based volatility, walk-forward validation | `analysis/significance.py`, `research/run_validation.py` | Real; refuses small samples |
| **Machine learning** — classification, regression, RL | **Nothing trained.** A hand-weighted quality score (0–100) that gates signals | `trading_engine/evaluation.py`, `ai_analysis/` | Measured at **−0.18R/trade**. Off by one setting. |
| **Risk management** — sizing, stop-loss, drawdown | Size derived from stop distance, 0.25%/trade, −1% daily lock, −5% drawdown halt, monthly 12% | `risk_management/risk_manager.py`, `config/risk.yaml` | This is the strongest part of the system |
| **Execution** — APIs, orders, slippage | MT5 and Binance adapters, paper broker, slippage + commission model, retry, reconciliation | `trading_engine/execution/*.py`, `costs.py` | Real adapters; Binance is geo-blocked from some hosts and says so |

## The stack you listed, and what this project uses instead

| Your list | This project | Why |
| --- | --- | --- |
| Python | Python 3.11+ | Same |
| **Freqtrade** | Not used | Freqtrade is a full framework with its own config/strategy lifecycle. This project's loop is ~600 readable lines you can audit; adopting Freqtrade would hide the risk logic that is the actual product. Ideas *were* borrowed (dry-run discipline, hyperopt-free caution). |
| **CCXT** | Not used | Three venues are supported (MT5, Binance spot, Binance futures) with hand-written adapters. CCXT is excellent when you need 100 venues — and it would add a dependency that can change order semantics under you. |
| **TensorFlow / PyTorch** | Not installed | There is no model. Installing a framework without a validated feature set is how projects get a 99% backtest and a 40% drawdown. |
| **TradingView** | Not integrated | Charts are drawn locally (`lightweight-charts`); no paid data, no proprietary indicators, no account. |

## What "learns to trade" would actually require

In order, and none of it is skippable:

1. **A labelled dataset that is not the backtest.** For classification: features at bar *t*, label = did
   price reach +2R before −1R within N bars. Computed walk-forward, with the clearing of overlapping
   labels handled, or the model memorises the future.
2. **Costs inside the labels.** A label that ignores spread, commission and funding trains a model to
   predict a profit that does not exist. This repo's own measured AI cost (−0.18R) is exactly what a
   cost-blind filter looks like.
3. **A baseline to beat.** Here it is: CORE 2018–2025, CAGR 31.6%, Sharpe 1.02, max drawdown 47.7%,
   walk-forward efficiency 0.15, out-of-sample −23.4%. A model that does not beat *that* on unseen data
   is not an improvement, it is a second opinion.
4. **An honest test set, opened once.** The sealed holdout exists in this repo (15.5% CAGR, Sharpe 0.62).
   Opening it repeatedly turns it into training data.
5. **A kill criterion.** Written before the experiment: "if the permutation p-value is above 0.05 on the
   walk-forward sample, the model does not ship." `analysis/significance.py` is already there for it.

**Where a model would plug in.** One function: `signal_quality(features) -> float` in
`trading_engine/evaluation.py`. Everything upstream (features) and downstream (risk, execution) already
exists and is tested. Swapping a hand-weighted score for a trained classifier changes one file — which is
why the rest of the system was built to be boring and measurable first.

**What it would take to convince me.** Not a curve. A table: walk-forward p-value, bootstrap interval on
mean R that excludes zero after costs, out-of-sample equity, and the same numbers with the model switched
off. Anything less is the −0.18R story again, told more confidently.

---

## One line for each promise this project will not make

- "Learns automatically" — nothing here trains itself.
- "Works with any broker" — symbol names decide that, and the app checks yours.
- "Guaranteed returns" — the published walk-forward efficiency is 0.15; that is the opposite of a guarantee.
- "AI-powered" — the AI layer is measured at a loss and can be turned off in Settings.
