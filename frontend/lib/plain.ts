// Plain-language helpers. The dashboard has a "Simple" view for people who have never
// traded before: every number gets a sentence, every rejection reason a translation.

export function marketCount(snap: any): number {
  return (snap?.markets ?? snap?.instruments ?? []).length;
}

export function statusHeadline(snap: any): { title: string; body: string; tone: "pos" | "amber" | "red" | "blue" } {
  const positions = snap?.positions ?? [];
  const running = snap?.running;
  const live = snap?.mode === "live";
  const risk = snap?.risk ?? {};

  if (risk.emergency_stop) {
    return { tone: "red", title: "Everything is stopped",
      body: "The emergency stop is on. The bot will not open any new trade until you switch it off in Settings." };
  }
  if (risk.daily_lock) {
    return { tone: "amber", title: "Resting for today",
      body: "You reached the daily loss limit you set, so the bot stops trading until tomorrow. This is the protection working as intended." };
  }
  if (risk.suspended) {
    return { tone: "amber", title: "Paused by you",
      body: "No new trades will be opened. Open trades keep their stop-loss and target." };
  }
  if (!running) {
    return { tone: "blue", title: "The bot is switched off",
      body: "Nothing is being traded right now. Press “Start the bot” when you are ready — it will look for trades and manage them for you." };
  }
  if (positions.length > 0) {
    return { tone: "pos", title: live ? `Trading live — ${positions.length} open trade${positions.length > 1 ? "s" : ""}`
                                     : `Practising — ${positions.length} open trade${positions.length > 1 ? "s" : ""}`,
      body: live
        ? "Real money is at work. Each trade already has a stop-loss (the most you can lose) and a target, so you do not need to watch it."
        : "Practice money only. Each trade carries a stop-loss and a target, exactly as it would with real money." };
  }
  return { tone: "pos", title: live ? "Trading live — no trade open" : "Practising — no trade open",
    body: `The bot is checking ${marketCount(snap) || "your"} markets every few seconds and waiting for a setup that is good enough to risk money on. Doing nothing is normal and healthy — most of the time there is nothing worth trading.` };
}

export const moneySentence = (snap: any): string => {
  const a = snap?.account ?? {};
  const risk = snap?.risk ?? {};
  const bal = Number(a.balance ?? 0);
  const day = Number(risk.day_pnl ?? 0);
  const trades = Number(risk.trades_today ?? 0);
  const dir = day > 0 ? "up" : day < 0 ? "down" : "flat";
  return `You have ${usd(bal)} in the account. Today it is ${dir} ${usd(Math.abs(day))} from ${trades} closed trade${trades === 1 ? "" : "s"}.`;
};

export const usd = (v: number) =>
  `${v < 0 ? "-" : ""}$${Math.abs(Number(v) || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

/** Translate an engine rejection into a sentence a beginner understands. */
export function plainReason(raw?: string): string {
  const s = (raw ?? "").toLowerCase();
  if (!s) return "Taken — all checks passed.";
  if (s.includes("too small") || s.includes("min notional") || s.includes("min_notional") || s.includes("below the minimum"))
    return "The smallest order this exchange allows would risk more than your per-trade limit, so the bot skipped it. Your money stays safe — this is the guard rail you asked for.";
  if (s.includes("long-only") || s.includes("long only") || s.includes("short signals are not executable"))
    return "This venue can only buy, and the setup said “sell”. So the bot skipped it instead of faking a short.";
  if (s.includes("quality") || s.includes("confidence"))
    return "The setup was not strong enough to meet the confidence threshold you set.";
  if (s.includes("spread"))
    return "The gap between the buy and sell price was too wide, which would eat the profit. Skipped.";
  if (s.includes("session") || s.includes("market is closed") || s.includes("closed"))
    return "That market is closed at the moment.";
  if (s.includes("drawdown"))
    return "The account drawdown limit was reached, so new trades are blocked to protect what is left.";
  if (s.includes("max open") || s.includes("position"))
    return "The bot already has as many open trades as you allowed.";
  if (s.includes("trades per day") || s.includes("max trades"))
    return "The daily trade limit was reached. Overtrading is a common beginner mistake, so it is capped.";
  if (s.includes("risk") || s.includes("margin"))
    return "The trade would have used more of your money than the risk rules allow. Skipped.";
  if (s.includes("volatil") || s.includes("atr"))
    return "The market was too calm or too wild for this strategy to trade safely.";
  if (s.includes("accept") || s.includes("executed"))
    return "Taken — all checks passed.";
  return "Skipped by the safety rules.";
}

/** One-line, human description of a strategy id. */
export function strategyName(id?: string): string {
  const map: Record<string, string> = {
    trend_following: "Riding a trend",
    breakout: "Breakout",
    mean_reversion: "Snap-back to average",
    momentum: "Momentum",
    scalping: "Quick small trades",
    swing: "Swing hold",
    range_trading: "Range trading",
  };
  if (!id) return "Strategy";
  return map[id] ?? id.replace(/_/g, " ");
}

/** Plain sentence for one signal row. */
export function signalSentence(s: any): string {
  const side = s?.side === "BUY" ? "buy" : "sell";
  const sym = String(s?.symbol ?? "").replace("USDT", "");
  const taken = (s?.status ?? "").toLowerCase() === "accepted";
  if (taken) return `Wanted to ${side} ${sym} — taken.`;
  return `Wanted to ${side} ${sym} — skipped.`;
}

export function modeSentence(snap: any): string {
  if (snap?.mode === "live") return "LIVE: real money is at risk.";
  if (snap?.mode === "paper") return "Practice mode: no real money is at risk.";
  return "Mode not set.";
}

export function venuePlainName(venue?: string): string {
  switch (venue) {
    case "binance_spot": return "Binance (spot — buy only)";
    case "binance_futures": return "Binance (futures — buy & sell)";
    case "mt5": return "MetaTrader 5";
    case "paper": return "Practice simulator";
    default: return venue ?? "—";
  }
}
