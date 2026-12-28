"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { cls, money } from "@/lib/format";
import { Badge } from "./Stat";

/* "Find me a trade" — search, analyse, then ask.

   One button runs a real scan of every enabled market, applies the strategies, the AI filter and
   the risk engine, and comes back with either:
     • one trade, fully sized, with the reasons and every risk check — and two buttons: place it or
       skip it. Nothing is sent until the human clicks; and
     • an honest "nothing qualifies" answer listing why each setup was rejected.

   The proposal expires in three minutes because prices move: confirming an old price would be a
   lie about the entry you were shown. */

type Proposal = any;

function Countdown({ expiresAt }: { expiresAt: number }) {
  const [left, setLeft] = useState(() => Math.max(0, Math.round(expiresAt - Date.now() / 1000)));
  useEffect(() => {
    const t = setInterval(() => setLeft(Math.max(0, Math.round(expiresAt - Date.now() / 1000))), 1000);
    return () => clearInterval(t);
  }, [expiresAt]);
  const mm = Math.floor(left / 60), ss = left % 60;
  return (
    <span className={cls("num text-[11px]", left <= 30 ? "text-terminal-red" : "text-terminal-dim")}>
      {left > 0 ? `expires in ${mm}:${String(ss).padStart(2, "0")}` : "expired — search again"}
    </span>
  );
}

export default function FindTrade({ simple = true, onDone }: { simple?: boolean; onDone?: () => void }) {
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [placing, setPlacing] = useState(false);
  const [placed, setPlaced] = useState<any>(null);
  const [err, setErr] = useState("");
  const [topUp, setTopUp] = useState(false);
  const timer = useRef<any>(null);

  const search = async () => {
    setBusy(true); setErr(""); setResult(null); setPlaced(null); setTopUp(false);
    try { setResult(await api.findTrade()); }
    catch (e: any) { setErr(e?.message || "the search failed"); }
    finally { setBusy(false); }
  };

  const confirm = async () => {
    if (!result?.proposal) return;
    setPlacing(true); setErr("");
    try {
      const r = await api.confirmTrade(result.proposal.id);
      if (r.ok) { setPlaced(r); setResult(null); onDone?.(); }
      else setErr(r.reason || "the app refused the trade");
    } catch (e: any) { setErr(e?.message || "could not confirm"); }
    finally { setPlacing(false); }
  };

  const cancel = async () => {
    if (result?.proposal) await api.cancelTrade(result.proposal.id).catch(() => {});
    setResult(null);
  };

  const resetPractice = async () => {
    try {
      await api.setPaperBalance(10000);
      setTopUp(false);
      setErr("");
      await search();
    } catch (e: any) { setErr(e?.message || "could not reset the practice balance"); }
  };

  const p: Proposal = result?.proposal;
  const rejected: any[] = result?.rejected ?? [];
  const minLotBlocked = rejected.some((r) => /min broker volume|min_notional|below/.test(r.reason || ""));
  const slotsFull = rejected.some((r) => /max open positions/i.test(r.reason || ""));
  const dailyFull = rejected.some((r) => /max trades per day/i.test(r.reason || ""));
  const limits = result?.limits ?? null;

  // one row per distinct reason, with how many setups it blocked — repetition hides the pattern
  const grouped = Object.values(
    rejected.reduce((acc: Record<string, any>, r) => {
      const key = `${r.symbol}|${r.reason}`;
      if (!acc[key]) acc[key] = { ...r, count: 0 };
      acc[key].count += 1;
      return acc;
    }, {}),
  ) as any[];

  return (
    <div className="panel p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-[10px] uppercase tracking-[0.16em] text-terminal-dim">One click</div>
          <div className="text-[13.5px] font-semibold">Let the bot find one trade for you</div>
          {simple && (
            <div className="text-[11.5px] text-terminal-dim mt-0.5">
              It checks every market, throws away the bad setups, sizes the good one — then shows you
              the trade and waits for your yes.
            </div>
          )}
        </div>
        <button
          onClick={search}
          disabled={busy || placing}
          className={cls(
            "px-3.5 py-2 rounded text-[12.5px] font-semibold border transition-colors",
            busy ? "border-terminal-line text-terminal-dim" : "border-terminal-accent/50 text-terminal-accent hover:bg-terminal-accent/10",
          )}
        >
          {busy ? "Searching every market…" : "Find me a trade"}
        </button>
      </div>

      {err && <div className="mt-2 text-[12px] text-terminal-red border border-terminal-red/40 rounded px-2 py-1.5">{err}</div>}

      {/* ------------------------------------------------ a trade to confirm */}
      {p && (
        <div className="mt-3 rounded border border-terminal-accent/50 bg-terminal-accent/5 p-3">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[15px] font-semibold">{p.symbol}</span>
            <Badge tone={p.side === "BUY" ? "pos" : "neg"}>{p.side}</Badge>
            <Badge tone="dim">{p.strategy} · {p.timeframe}</Badge>
            <Badge tone="blue">quality {p.quality}</Badge>
            <span className="ml-auto"><Countdown expiresAt={p.expires_at} /></span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-2.5">
            <Cell label="Entry" value={String(p.entry_now || p.entry)} />
            <Cell label="Stop-loss" value={String(p.stop_loss)} tone="neg" />
            <Cell label="Target" value={String(p.take_profit)} tone="pos" />
            <Cell label="Size" value={String(p.volume)} />
            <Cell label="You risk" value={money(p.risk_amount)} sub={`${p.risk_pct}% of the account`} tone="neg" />
            <Cell label="You aim for" value={money(p.reward_amount)} sub={`${p.risk_reward}R`} tone="pos" />
            <Cell label="Venue" value={p.venue} sub={p.long_only_venue ? "long only" : "long & short"} />
            <Cell label="Account" value={money(p.equity)} sub="practice" />
          </div>

          {p.bot_holds_new_entries && (
            <div className="mt-2 text-[11px] text-terminal-dim">
              While this offer is open, the bot will not open new trades on its own — so you are not
              racing your own bot for the last free slot. It resumes when you click either button or
              when the offer expires.
            </div>
          )}

          {p.reasons?.length > 0 && (
            <div className="mt-2.5">
              <div className="text-[10.5px] uppercase tracking-[0.14em] text-terminal-dim">Why this one</div>
              <ul className="mt-1 space-y-0.5">
                {p.reasons.map((r: string, i: number) => (
                  <li key={i} className="text-[12px] flex gap-1.5"><span className="text-terminal-accent">✓</span><span>{r}</span></li>
                ))}
                {(p.confluence ?? []).slice(0, 3).map((r: string, i: number) => (
                  <li key={`c${i}`} className="text-[12px] flex gap-1.5"><span className="text-terminal-blue">+</span><span>{r}</span></li>
                ))}
              </ul>
            </div>
          )}

          {p.research && (
            <div className="mt-2.5 rounded border border-terminal-line/70 p-2">
              <div className="flex items-center justify-between gap-2">
                <div className="text-[10.5px] uppercase tracking-[0.14em] text-terminal-dim">
                  Research brief — what the live data says
                </div>
                <div className="text-[10.5px] text-terminal-dim">
                  {p.research.score}% supporting · {p.research.supports} for · {p.research.warns} warn ·{" "}
                  {p.research.against} against · {p.research.unknown} not checked
                </div>
              </div>
              <div className="mt-1 text-[12px] font-semibold">{p.research.verdict}</div>
              <ul className="mt-1 space-y-0.5">
                {p.research.checks.map((c: any, i: number) => (
                  <li key={i} className="text-[11.5px] flex gap-1.5 leading-snug"
                      title={c.why || ""}>
                    <span className={
                      c.verdict === "supports" ? "text-terminal-accent"
                      : c.verdict === "against" ? "text-terminal-red"
                      : c.verdict === "warns" ? "text-terminal-amber" : "text-terminal-dim"
                    }>
                      {c.verdict === "supports" ? "✓" : c.verdict === "against" ? "✕"
                       : c.verdict === "warns" ? "!" : "–"}
                    </span>
                    <span><b className="font-semibold">{c.name}:</b> {c.reading}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-1 text-[10.5px] text-terminal-dim leading-relaxed">
                As of {String(p.research.as_of).replace("T", " ").slice(0, 19)} UTC
                {p.research.venue ? ` · ${p.research.venue} data` : ""}. This describes the setup; it does
                not predict the outcome.
              </div>
            </div>
          )}

          <div className="mt-2 text-[11px] text-terminal-amber border-t border-terminal-line/60 pt-2 leading-relaxed">
            Honest context: this setup family measured <b>−0.18R per trade</b> after costs on 1,322 real
            trades. The stop-loss and this confirmation exist so one bad trade stays one bad trade.
            {p.venue === "paper" && " This is practice money."}
          </div>

          <div className="flex flex-wrap gap-2 mt-2.5">
            <button onClick={confirm} disabled={placing}
              className="px-3 py-1.5 rounded text-[12.5px] font-semibold bg-terminal-accent/20 border border-terminal-accent/60 text-terminal-accent hover:bg-terminal-accent/30 disabled:opacity-50">
              {placing ? "Placing…" : `Yes — place this ${p.side.toLowerCase()}`}
            </button>
            <button onClick={cancel} disabled={placing}
              className="px-3 py-1.5 rounded text-[12.5px] border border-terminal-line text-terminal-text/80 hover:border-terminal-red/60">
              No thanks
            </button>
          </div>
        </div>
      )}

      {/* ------------------------------------------------ nothing to trade */}
      {result && !p && (
        <div className="mt-3 rounded border border-terminal-line/70 p-3">
          <div className="text-[12.5px] font-semibold">No trade worth your money right now.</div>
          {limits && (
            <div className="mt-1 text-[11px] text-terminal-dim">
              Your limits right now: {limits.trades_today} of {limits.max_trades_per_day} trades used today ·{" "}
              {limits.open_positions} of {limits.max_open_positions} position slot(s) occupied
            </div>
          )}
          {dailyFull && (
            <div className="mt-2 rounded border border-terminal-amber/50 bg-terminal-amber/5 px-2 py-1.5 text-[12px] leading-relaxed">
              <b>You have used every trade your settings allow today.</b> Nothing was blocked for being a
              bad trade — the daily cap stopped it, which is the rule that keeps a bad afternoon from
              becoming a bad month. The count resets at midnight UTC, or you can raise the cap in
              Settings if you understand the cost.
            </div>
          )}
          {slotsFull && (
            <div className="mt-2 rounded border border-terminal-line/80 bg-terminal-line/10 px-2 py-1.5 text-[12px] leading-relaxed">
              At least one setup was blocked because you already hold the maximum number of open trades
              your settings allow. That is the limit doing its job. Paper accounts can free the slot by
              closing what is open.
              <div className="mt-1.5">
                <button onClick={async () => { await api.closeAll().catch(() => {}); await search(); }}
                  className="px-2 py-1 rounded border border-terminal-amber/50 text-terminal-amber text-[11.5px] hover:bg-terminal-amber/10">
                  Close the open trade(s) and search again
                </button>
              </div>
            </div>
          )}
          <div className="text-[12px] text-terminal-text/80 mt-1 leading-relaxed">{result.reason}</div>
          <div className="text-[11px] text-terminal-dim mt-1">
            {result.scanned} markets checked · {result.setups} setups found · {result.rejected?.length ?? 0} rejected
          </div>
          {grouped.length > 0 && (
            <details className="mt-2" open={grouped.length <= 3}>
              <summary className="text-[11.5px] text-terminal-dim cursor-pointer">
                Why each one was rejected ({rejected.length} setups)
              </summary>
              <ul className="mt-1 space-y-1">
                {grouped.slice(0, 10).map((r, i) => (
                  <li key={i} className="text-[11.5px] flex gap-2">
                    <span className="font-semibold w-20 shrink-0">{r.symbol}</span>
                    <span className="text-terminal-dim">{r.reason}{r.count > 1 ? ` ×${r.count}` : ""}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}
          {minLotBlocked && !topUp && (
            <div className="mt-2 rounded border border-terminal-amber/40 bg-terminal-amber/5 p-2">
              <div className="text-[11.5px] leading-relaxed">
                Some of these were blocked because the <b>smallest position the broker allows</b> would
                risk more than your per-trade limit. The bot will not oversize to fit — that rule is
                what keeps a small account alive. On a practice account you can give yourself more
                practice money, which makes the smallest position affordable without changing the risk
                per trade.
              </div>
              <button onClick={() => setTopUp(true)}
                className="mt-1.5 text-[11.5px] px-2 py-1 rounded border border-terminal-amber/50 text-terminal-amber hover:bg-terminal-amber/10">
                Set practice balance to $10,000 (fake money) and search again
              </button>
            </div>
          )}
          {topUp && (
            <div className="mt-2 flex items-center gap-2">
              <button onClick={resetPractice}
                className="text-[11.5px] px-2 py-1 rounded border border-terminal-accent/50 text-terminal-accent hover:bg-terminal-accent/10">
                Confirm: reset practice balance to $10,000
              </button>
              <button onClick={() => setTopUp(false)} className="text-[11.5px] text-terminal-dim">cancel</button>
            </div>
          )}
        </div>
      )}

      {/* ------------------------------------------------ placed */}
      {placed && (
        <div className="mt-3 rounded border border-terminal-accent/50 bg-terminal-accent/10 p-3">
          <div className="text-[12.5px] font-semibold text-terminal-accent">Trade placed.</div>
          <div className="text-[12px] mt-1">{placed.message}</div>
          <div className="text-[11px] text-terminal-dim mt-1">
            The stop-loss and target are already attached to the position — they live on the broker,
            not in this browser tab.
          </div>
          <button onClick={() => { setPlaced(null); }} className="mt-2 text-[11.5px] text-terminal-dim hover:text-terminal-accent">
            close this
          </button>
        </div>
      )}
    </div>
  );
}

function Cell({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "pos" | "neg" }) {
  return (
    <div className="rounded border border-terminal-line/60 px-2 py-1.5">
      <div className="text-[9.5px] uppercase tracking-[0.13em] text-terminal-dim">{label}</div>
      <div className={cls("num text-[13px] font-semibold", tone === "pos" ? "text-terminal-accent" : tone === "neg" ? "text-terminal-red" : "")}>{value}</div>
      {sub && <div className="text-[9.5px] text-terminal-dim">{sub}</div>}
    </div>
  );
}
