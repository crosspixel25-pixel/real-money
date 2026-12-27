"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { money, pct, cls } from "@/lib/format";
import { Panel, Badge } from "./Stat";

export default function BacktestPanel() {
  const [symbol, setSymbol] = useState("EURUSD");
  const [strategy, setStrategy] = useState("trend_following");
  const [bars, setBars] = useState(3000);
  const [res, setRes] = useState<any>(null);
  const [cmp, setCmp] = useState<any>(null);
  const [wf, setWf] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [strategies, setStrategies] = useState<string[]>([]);

  useEffect(() => { api.strategies().then((r) => setStrategies(r.map((s: any) => s.name))).catch(() => {}); }, []);

  const payload = { symbol, strategy, bars, timeframe: "M15", source: "auto" };

  async function run() {
    setBusy(true); setError(""); setRes(null); setWf(null);
    try { setRes(await api.backtest(payload)); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function compare() {
    setBusy(true); setError(""); setCmp(null);
    try { setCmp(await api.compare({ ...payload, strategies: strategies.length ? undefined : undefined })); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function walkFwd() {
    setBusy(true); setError(""); setWf(null);
    try { setWf(await api.walkForward(payload)); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(false); }
  }

  return (
    <div className="space-y-3">
      <Panel title="Backtest console" right={<Badge tone="amber">hypothetical results</Badge>}>
        <div className="p-3 flex flex-wrap items-end gap-2">
          <label className="block">
            <span className="text-[10px] uppercase tracking-wider text-terminal-dim">Symbol</span>
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)} className="mt-1 block bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[12px] font-mono">
              {["EURUSD", "GBPUSD", "USDJPY", "XAUUSD", "XAGUSD", "BTCUSD", "ETHUSD", "US30", "NAS100", "SPX500"].map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-[10px] uppercase tracking-wider text-terminal-dim">Strategy</span>
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)} className="mt-1 block bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[12px] font-mono">
              {strategies.map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          <label className="block">
            <span className="text-[10px] uppercase tracking-wider text-terminal-dim">Bars</span>
            <input type="number" value={bars} onChange={(e) => setBars(Number(e.target.value))} className="mt-1 block w-24 bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[12px] font-mono" />
          </label>
          <button onClick={run} disabled={busy} className="btn btn-accent">run backtest</button>
          <button onClick={compare} disabled={busy} className="btn btn-ghost">compare all strategies</button>
          <button onClick={walkFwd} disabled={busy} className="btn btn-ghost">walk-forward</button>
        </div>
        {error && <div className="px-3 pb-3 text-[11px] text-terminal-red">{error}</div>}
        <p className="px-3 pb-3 text-[10px] text-terminal-dim">
          Data source: MT5 history when this host has the terminal, otherwise deterministic synthetic history
          (labelled in the response). Spread, commission and slippage are simulated; both-stop-and-target bars resolve to the stop.
        </p>
      </Panel>

      {res && (
        <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2">
          {[["Trades", res.trades], ["Win rate", pct(res.win_rate, 1)], ["Net P/L", money(res.profit)],
            ["Profit factor", (res.profit_factor ?? 0).toFixed(2)], ["Expectancy", money(res.expectancy)],
            ["Max DD", pct(res.max_drawdown_pct, 2)], ["Sharpe", (res.sharpe ?? 0).toFixed(2)],
            ["Return", pct(res.return_pct, 2)]].map(([k, v]) => (
            <div key={k as string} className="panel px-3 py-2">
              <div className="text-[10px] uppercase tracking-wider text-terminal-dim">{k}</div>
              <div className="num text-[16px] font-semibold">{v as any}</div>
            </div>
          ))}
        </div>
      )}

      {res?.skips && (
        <Panel title="Filtered rejections" right={<Badge tone="dim">{res.data_source}</Badge>}>
          <div className="p-3 grid grid-cols-3 gap-2 text-[12px]">
            {Object.entries(res.skips).map(([k, v]: any) => (
              <div key={k} className="flex justify-between border-b border-terminal-line/50 py-1">
                <span className="text-terminal-dim">{k.replace(/_/g, " ")}</span><span className="num">{v}</span>
              </div>
            ))}
            {Object.keys(res.skips).length === 0 && <span className="text-terminal-dim">No rejections recorded.</span>}
          </div>
        </Panel>
      )}

      {cmp?.results && (
        <Panel title="Strategy comparison" right={<Badge tone="dim">{cmp.data_source}</Badge>}>
          <table className="w-full">
            <thead><tr>{["Strategy", "Trades", "Win %", "Net P/L", "PF", "Expectancy", "Max DD", "Sharpe", "Return"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {cmp.results.map((r: any) => (
                <tr key={r.strategy}>
                  <td className="td font-semibold">{r.strategy}</td>
                  <td className="td num">{r.trades ?? r.error}</td>
                  <td className="td num">{pct(r.win_rate ?? 0, 1)}</td>
                  <td className={cls("td num", (r.profit ?? 0) >= 0 ? "pos" : "neg")}>{money(r.profit ?? 0)}</td>
                  <td className="td num">{(r.profit_factor ?? 0).toFixed(2)}</td>
                  <td className="td num">{money(r.expectancy ?? 0)}</td>
                  <td className="td num text-terminal-red">{pct(r.max_drawdown_pct ?? 0, 2)}</td>
                  <td className="td num">{(r.sharpe ?? 0).toFixed(2)}</td>
                  <td className={cls("td num", (r.return_pct ?? 0) >= 0 ? "pos" : "neg")}>{pct(r.return_pct ?? 0, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>
      )}

      {wf?.folds && (
        <Panel title="Walk-forward validation" right={<Badge tone={wf.robust ? "pos" : "neg"}>{wf.robust ? "robust" : "fragile"}</Badge>}>
          <table className="w-full">
            <thead><tr>{["Fold", "SL ×ATR", "TP ×ATR", "IS PF", "OOS PF", "OOS trades", "OOS return"].map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {wf.folds.map((f: any) => (
                <tr key={f.fold}>
                  <td className="td">{f.fold}</td>
                  <td className="td num">{f.chosen_sl}</td>
                  <td className="td num">{f.chosen_tp}</td>
                  <td className="td num">{(f.in_sample.profit_factor ?? 0).toFixed(2)}</td>
                  <td className="td num">{(f.out_of_sample.profit_factor ?? 0).toFixed(2)}</td>
                  <td className="td num">{f.out_of_sample.trades}</td>
                  <td className={cls("td num", (f.out_of_sample.return_pct ?? 0) >= 0 ? "pos" : "neg")}>{pct(f.out_of_sample.return_pct ?? 0, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="px-3 py-2 text-[10px] text-terminal-dim">{wf.note}</p>
        </Panel>
      )}
    </div>
  );
}
