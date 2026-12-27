"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cls, money } from "@/lib/format";
import { Panel, Badge } from "./Stat";

export default function Settings({ snap, onRefresh }: { snap: any; onRefresh: () => void }) {
  const cfg = snap?.config ?? {};
  const risk = snap?.risk ?? {};
  const [form, setForm] = useState<any>({
    risk_per_trade_pct: risk.risk_per_trade_pct ?? 0.25,
    max_daily_loss_pct: risk.max_daily_loss_pct ?? 1,
    max_open_positions: risk.max_open_positions ?? 1,
    max_trades_per_day: risk.max_trades_per_day ?? 3,
    max_drawdown_pct: risk.max_drawdown_pct ?? 5,
    min_risk_reward: risk.min_risk_reward ?? 2,
  });
  const [phrase, setPhrase] = useState("");
  const [expected, setExpected] = useState("");
  const [msg, setMsg] = useState("");
  const [feas, setFeas] = useState<any>(null);
  const allStrategies = ["scalping", "trend_following", "ma_crossover", "rsi_reversal", "macd_confirmation", "breakout", "multi_timeframe"];
  const [strategies, setStrategies] = useState<string[]>(cfg.strategies ?? allStrategies);
  const [enabledInstruments, setEnabledInstruments] = useState<string[]>(
    (cfg.instruments ?? []).filter((i: any) => i.enabled).map((i: any) => i.symbol)
  );

  useEffect(() => { api.livePhrase().then((r) => setExpected(r.phrase)).catch(() => {}); }, []);
  useEffect(() => { api.feasibility().then(setFeas).catch(() => {}); }, [snap?.cycle]);

  async function saveRisk() {
    try {
      await api.updateRisk(form);
      setMsg("Risk configuration saved. Restart the engine to apply.");
      onRefresh();
    } catch (e: any) { setMsg(`Error: ${e.message}`); }
  }

  async function restart(mode: string) {
    try {
      await api.stop();
      const instruments = (cfg.instruments ?? []).map((i: any) => ({ ...i, enabled: enabledInstruments.includes(i.symbol) }));
      await api.start({ mode, risk: form, instruments, strategies, session_filter: snap?.session === "closed" ? false : undefined });
      setMsg(`Engine restarted in ${mode} mode.`);
      onRefresh();
    } catch (e: any) { setMsg(`Error: ${e.message}`); }
  }

  async function authorize() {
    try {
      await api.authorizeLive(phrase);
      setMsg("Live trading authorized for this process. This resets on restart.");
      onRefresh();
    } catch (e: any) { setMsg(`Error: ${e.message}`); }
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
      <Panel title="Trading mode" right={<Badge tone={snap?.mode === "live" ? "neg" : "blue"}>{snap?.mode}</Badge>}>
        <div className="p-3 space-y-3">
          <p className="text-[11px] text-terminal-dim leading-relaxed">
            Paper mode simulates fills with spread, slippage and commission against live prices.
            Live mode sends real orders to MetaTrader 5 and stays locked until the authorization phrase is entered.
          </p>
          <div className="flex flex-wrap gap-1.5">
            {["paper", "live"].map((m) => (
              <button key={m} onClick={() => restart(m)}
                className={cls("btn", m === "live" ? "btn-danger" : "btn-accent")}>
                restart in {m}
              </button>
            ))}
            <button onClick={() => api.stop().then(onRefresh)} className="btn btn-ghost">stop engine</button>
          </div>
          <div className="border-t border-terminal-line pt-3">
            <div className="text-[10px] uppercase tracking-wider text-terminal-dim mb-1">Live authorization phrase</div>
            {expected ? (
              <>
                <code className="block text-[11px] font-mono text-terminal-amber bg-terminal-bg border border-terminal-line rounded p-2 mb-2">{expected}</code>
                <div className="flex gap-1.5">
                  <input value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder="type the phrase exactly"
                    className="flex-1 bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[11px] font-mono outline-none focus:border-terminal-red/60" />
                  <button onClick={authorize} className="btn btn-danger">authorize</button>
                </div>
              </>
            ) : <p className="text-[11px] text-terminal-dim">Start the engine to load the phrase.</p>}
          </div>
        </div>
      </Panel>

      <Panel title="Risk configuration">
        <div className="p-3 grid grid-cols-2 gap-2">
          {[
            ["risk_per_trade_pct", "Risk / trade %", 0.01],
            ["max_daily_loss_pct", "Daily loss limit %", 0.1],
            ["max_open_positions", "Max open positions", 1],
            ["max_trades_per_day", "Max trades / day", 1],
            ["max_drawdown_pct", "Max drawdown %", 0.5],
            ["min_risk_reward", "Min reward : risk", 0.1],
          ].map(([k, label, step]) => (
            <label key={k as string} className="block">
              <span className="text-[10px] uppercase tracking-wider text-terminal-dim">{label}</span>
              <input type="number" step={step as number} value={form[k as string]}
                onChange={(e) => setForm({ ...form, [k as string]: Number(e.target.value) })}
                className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[12px] font-mono outline-none focus:border-terminal-accent/60" />
            </label>
          ))}
          <div className="col-span-2 flex justify-end"><button onClick={saveRisk} className="btn btn-accent">save risk config</button></div>
        </div>
      </Panel>

      <Panel title="Strategies">
        <div className="p-3 grid grid-cols-2 gap-1.5">
          {allStrategies.map((s) => (
            <label key={s} className="flex items-center gap-2 text-[12px] text-terminal-text/90">
              <input type="checkbox" checked={strategies.includes(s)}
                onChange={(e) => setStrategies(e.target.checked ? [...strategies, s] : strategies.filter((x) => x !== s))}
                className="accent-[#00e08a]" />
              {s.replace(/_/g, " ")}
            </label>
          ))}
          <div className="col-span-2 text-[10px] text-terminal-dim">Applied when the engine restarts.</div>
        </div>
      </Panel>

      <Panel title="Instruments">
        <div className="p-3 grid grid-cols-2 gap-1.5">
          {(cfg.instruments ?? []).map((i: any) => (
            <label key={i.symbol} className="flex items-center gap-2 text-[12px]">
              <input type="checkbox" checked={enabledInstruments.includes(i.symbol)}
                onChange={(e) => setEnabledInstruments(e.target.checked ? [...enabledInstruments, i.symbol] : enabledInstruments.filter((x) => x !== i.symbol))}
                className="accent-[#00e08a]" />
              <span className="font-semibold">{i.symbol}</span>
              <span className="text-terminal-dim text-[10px]">{i.asset_class} · {i.timeframe} · max spread {i.max_spread_points}</span>
            </label>
          ))}
        </div>
      </Panel>

      <Panel title="Position-size feasibility" className="xl:col-span-2" right={<Badge tone="amber">sub-$100 account reality check</Badge>}>
        <div className="p-3">
          <p className="text-[11px] text-terminal-dim mb-2">
            The engine refuses any trade whose minimum broker volume would exceed the risk budget. Budget at current equity:
            <span className="num text-terminal-text"> {feas ? money(feas.risk_budget, 4) : "—"}</span>
          </p>
          <table className="w-full">
            <thead><tr>{["Instrument", "SL distance", "Risk / lot", "Min lot", "Min-lot risk", "Fits budget?"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {(feas?.instruments ?? []).map((r: any) => (
                <tr key={r.symbol}>
                  <td className="td font-semibold">{r.symbol}</td>
                  <td className="td num">{r.sl_distance}</td>
                  <td className="td num">{money(r.risk_per_lot)}</td>
                  <td className="td num">{r.min_lot}</td>
                  <td className="td num">{money(r.min_lot_risk, 4)}</td>
                  <td className="td">{r.feasible ? <Badge tone="pos">yes</Badge> : <Badge tone="neg">skipped</Badge>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {msg && <div className="xl:col-span-2 text-[11px] font-mono text-terminal-amber border border-terminal-amber/30 bg-terminal-amber/5 rounded p-2">{msg}</div>}
    </div>
  );
}
