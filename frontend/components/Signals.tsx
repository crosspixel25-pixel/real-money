"use client";
import { useState } from "react";
import { price, cls, timeAgo } from "@/lib/format";
import { Panel, Badge, SymDot } from "./Stat";

export default function Signals({ snap }: { snap: any }) {
  const signals = snap?.signals ?? [];
  const [sel, setSel] = useState<number | null>(null);
  const selected = sel !== null ? signals[sel] : null;
  const accepted = signals.filter((s: any) => s.status === "accepted").length;

  return (
    <div className="grid grid-cols-1 xl:grid-cols-3 gap-3">
      <Panel title="AI signals" className="xl:col-span-2" right={
        <div className="flex gap-1"><Badge tone="pos">{accepted} accepted</Badge><Badge tone="neg">{signals.length - accepted} rejected</Badge></div>
      }>
        <table className="w-full">
          <thead className="sticky top-0 bg-terminal-panel z-10"><tr>
            {["Time", "Instrument", "Dir", "Strategy", "Quality", "Entry", "SL", "TP", "R:R", "Status"].map((h) => <th key={h} className="th">{h}</th>)}
          </tr></thead>
          <tbody>
            {signals.map((s: any, i: number) => (
              <tr key={i} onClick={() => setSel(i)} className={cls("cursor-pointer row-hover", sel === i && "bg-terminal-panel2/70")}>
                <td className="td text-terminal-dim">{timeAgo(s.created_at)}</td>
                <td className="td font-medium">
                  <span className="flex items-center gap-2"><SymDot symbol={s.symbol} />{s.symbol}</span>
                </td>
                <td className="td">
                  <span className={cls("pill", s.side === "BUY" ? "pill-buy" : "pill-sell")}>{s.side}</span>
                </td>
                <td className="td">{s.strategy}</td>
                <td className="td">
                  <div className="flex items-center gap-1.5">
                    <div className="w-10 h-1 rounded bg-terminal-line overflow-hidden">
                      <div className={cls("h-full", (s.quality ?? 0) >= 70 ? "bg-terminal-accent" : (s.quality ?? 0) >= 55 ? "bg-terminal-amber" : "bg-terminal-red")}
                        style={{ width: `${Math.min(100, s.quality ?? 0)}%` }} />
                    </div>
                    <span className="num text-[11px]">{Math.round(s.quality ?? 0)}</span>
                  </div>
                </td>
                <td className="td num">{price(s.entry)}</td>
                <td className="td num text-terminal-red">{price(s.stop_loss)}</td>
                <td className="td num text-terminal-accent">{price(s.take_profit)}</td>
                <td className="td num">{Number(s.risk_reward ?? 0).toFixed(2)}</td>
                <td className="td">{s.status === "accepted" ? <Badge tone="pos">accepted</Badge> : <Badge tone="neg">rejected</Badge>}</td>
              </tr>
            ))}
            {signals.length === 0 && <tr><td className="td text-terminal-dim" colSpan={10}>No signals in this cycle.</td></tr>}
          </tbody>
        </table>
      </Panel>

      <Panel title="Why this signal" right={selected && <Badge tone={selected.status === "accepted" ? "pos" : "neg"}>{selected.status}</Badge>}>
        {!selected ? (
          <div className="p-4 text-[12px] text-terminal-dim">
            Select a signal to see the full reasoning: confluence, conflicts, AI assessment and each risk check.
          </div>
        ) : (
          <div className="p-3 space-y-3 text-[12px]">
            <div className="flex items-center gap-2">
              <span className="font-semibold">{selected.symbol}</span>
              <span className={cls("num font-bold", selected.side === "BUY" ? "pos" : "neg")}>{selected.side}</span>
              <span className="text-terminal-dim">{selected.strategy}</span>
            </div>
            {selected.rejection_reason && (
              <div className="border border-terminal-red/30 bg-terminal-red/5 rounded p-2 text-terminal-red text-[11px]">{selected.rejection_reason}</div>
            )}
            {!!selected.confluence?.length && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">Confluence</div>
                <ul className="space-y-1">{selected.confluence.map((c: string, i: number) => <li key={i} className="text-terminal-accent">✓ {c}</li>)}</ul>
              </div>
            )}
            {!!selected.conflicts?.length && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">Conflicts</div>
                <ul className="space-y-1">{selected.conflicts.map((c: string, i: number) => <li key={i} className="text-terminal-red">✕ {c}</li>)}</ul>
              </div>
            )}
            {!!selected.reasons?.length && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">Rationale</div>
                <ul className="space-y-1 text-terminal-text/80">{selected.reasons.map((c: string, i: number) => <li key={i}>• {c}</li>)}</ul>
              </div>
            )}
            {selected.risk && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">Risk checks</div>
                <div className="grid grid-cols-2 gap-1 font-mono text-[10px]">
                  {Object.entries(selected.risk).map(([k, v]: any) => (
                    <div key={k} className="flex justify-between border-b border-terminal-line/50 py-0.5">
                      <span className="text-terminal-dim">{k}</span>
                      <span className={v === false ? "text-terminal-red" : "text-terminal-text"}>{String(v)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {selected.ai && (
              <div>
                <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">AI assessment</div>
                <p className="text-terminal-text/80">{selected.ai.verdict} · quality {Math.round(selected.ai.quality ?? 0)} · volatility {selected.ai.volatility_regime}</p>
                <ul className="mt-1 space-y-0.5 text-[11px] text-terminal-dim">
                  {(selected.ai.explanation ?? []).map((e: string, i: number) => <li key={i}>— {e}</li>)}
                </ul>
              </div>
            )}
          </div>
        )}
      </Panel>
    </div>
  );
}
