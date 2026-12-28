"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { cls } from "@/lib/format";
import { Panel, Badge, Kpi } from "./Stat";

/* MetaTrader 5 terminal, as it actually is on this machine.

   The MT5 Python package exists only on Windows. This panel therefore does one of two things: it
   reports the terminal's own numbers (build, path, whether algorithmic trading is allowed, which
   account is logged in), or it says plainly that there is no terminal here and what to do about it.
   It never draws a green light without a terminal behind it.                                              */

type Terminal = {
  usable: boolean; platform: string; windows_only: boolean;
  terminal_found_at: string[]; terminal_on_path: string | null;
  accounts_configured: { id: number; label: string; login: number | null; server: string | null }[];
  probe: any; next_step: string; guide: string; note: string;
};

export default function Mt5Terminal({ snap, onRefresh }: { snap: any; onRefresh?: () => void }) {
  const [t, setT] = useState<Terminal | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [symbols, setSymbols] = useState<any>(null);
  const [symbolBusy, setSymbolBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true); setErr("");
    try { setT(await api.mt5Terminal()); }
    catch (e: any) { setErr(e.message); }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const mt5Account = (t?.accounts_configured ?? [])[0];

  async function checkSymbols() {
    if (!mt5Account) return;
    setSymbolBusy(true);
    try { setSymbols(await api.symbolMap(mt5Account.id)); }
    catch (e: any) { setSymbols({ ok: false, detail: e.message }); }
    finally { setSymbolBusy(false); }
  }

  return (
    <div className="space-y-3">
      <section className="card card-pad">
        <div className="flex flex-wrap items-start gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="text-[15px] font-semibold tracking-tight">MetaTrader 5 terminal</h2>
              <Badge tone={t?.usable ? "pos" : "amber"}>{busy ? "checking…" : t?.usable ? "usable" : "not on this machine"}</Badge>
            </div>
            <p className="text-[12.5px] text-terminal-dim mt-1 leading-relaxed max-w-3xl">
              {t?.usable
                ? "The terminal answered. Everything below is what it said about itself — no orders are placed by this panel."
                : "This is what the app found. A MetaTrader 5 terminal cannot be created by the app; it has to run on Windows."}
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button onClick={() => void load()} disabled={busy} className="btn btn-ghost">
              {busy ? "checking…" : "Check again"}
            </button>
            <a href="/mt5-brokers.html" target="_blank" rel="noopener" className="btn btn-ghost">which brokers work</a>
          </div>
        </div>

        {err && <p className="mt-3 text-[12px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-[10px] px-3 py-2">{err}</p>}

        {t && (
          <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-4">
            <Kpi label="This host" value={t.platform} sub={t.windows_only ? "the MT5 package is Windows-only" : ""} />
            <Kpi label="Python package" value={t.probe?.package_installed ? "installed" : "missing"}
              tone={t.probe?.package_installed ? "pos" : "neg"}
              sub={t.probe?.package_installed ? "MetaTrader5 imported" : "cannot be installed on Linux/macOS"} />
            <Kpi label="Terminal on disk" value={t.terminal_found_at?.length ? "found" : "not found"}
              tone={t.terminal_found_at?.length ? "pos" : "neutral"}
              sub={t.terminal_found_at?.[0] ?? t.terminal_on_path ?? "looked in the default Windows paths"} />
            <Kpi label="Accounts configured" value={String(t.accounts_configured?.length ?? 0)}
              sub={t.accounts_configured?.[0]?.server ?? "none linked yet"} />
          </div>
        )}

        {t && !t.usable && (
          <div className="mt-4 rounded-[10px] border border-terminal-amber/30 bg-terminal-amber/[0.05] px-3.5 py-3 text-[12.5px] leading-relaxed">
            <b className="text-terminal-amber">Why it says “not on this machine”:</b>{" "}
            {t.probe?.reason ?? "no terminal was found"}. {t.next_step}
          </div>
        )}

        {t?.usable && t.probe && (
          <div className="mt-4 grid grid-cols-2 md:grid-cols-4 gap-x-6 gap-y-4">
            <Kpi label="Build" value={String(t.probe.build ?? "—")} sub={t.probe.company ?? ""} />
            <Kpi label="Connected to broker" value={t.probe.connected_to_broker ? "yes" : "no"}
              tone={t.probe.connected_to_broker ? "pos" : "neg"} sub="terminal_info().connected" />
            <Kpi label="Algorithmic trading" value={t.probe.algo_trading_allowed ? "allowed" : "blocked"}
              tone={t.probe.algo_trading_allowed ? "pos" : "neg"}
              sub="Tools → Options → Expert Advisors" />
            <Kpi label="Symbols visible" value={String(t.probe.symbols_visible ?? "—")} sub="from the Market Watch" />
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        <Panel title="Accounts on this installation"
          right={<Badge tone={(t?.accounts_configured?.length ?? 0) ? "blue" : "dim"}>
            {t?.accounts_configured?.length ?? 0}</Badge>}>
          <div className="p-4 space-y-3 text-[12.5px]">
            {!t?.accounts_configured?.length && (
              <p className="text-terminal-dim leading-relaxed">
                No MT5 account is linked. Use <b className="text-terminal-text">Guided setup</b> → MetaTrader 5 and enter
                login, password and the exact server name from your broker.
              </p>
            )}
            {(t?.accounts_configured ?? []).map((a) => (
              <div key={a.id} className="rounded-[10px] border border-terminal-line px-3 py-2">
                <div className="flex items-center gap-2">
                  <span className="font-medium">{a.label}</span>
                  <span className="num text-terminal-dim">{a.login ?? "—"}</span>
                  <span className="ml-auto text-[11px] text-terminal-dim">{a.server ?? "—"}</span>
                </div>
              </div>
            ))}
            {mt5Account && (
              <div className="pt-1">
                <button onClick={checkSymbols} disabled={symbolBusy}
                  className="btn btn-accent disabled:opacity-50">
                  {symbolBusy ? "asking the terminal…" : "Check my symbol names"}
                </button>
                {symbols && (
                  <div className="mt-2.5">
                    {symbols.ok ? (
                      <>
                        <div className="text-terminal-accent font-medium">
                          {Object.keys(symbols.mapped ?? {}).length} of{" "}
                          {Object.keys(symbols.mapped ?? {}).length + (symbols.unmapped?.length ?? 0)} instruments found
                        </div>
                        <ul className="mt-1 space-y-0.5 text-[12px]">
                          {Object.entries(symbols.mapped ?? {}).map(([want, got]) => (
                            <li key={want}><span className="text-terminal-accent">✓</span> <b>{want}</b> → {String(got)}</li>
                          ))}
                          {(symbols.unmapped ?? []).map((w: string) => (
                            <li key={w}><span className="text-terminal-amber">!</span> <b>{w}</b> is not offered by this broker</li>
                          ))}
                        </ul>
                      </>
                    ) : (
                      <p className="text-[12px] text-terminal-amber leading-relaxed rounded-[10px] border border-terminal-amber/30 bg-terminal-amber/[0.05] px-3 py-2">
                        {symbols.detail}
                      </p>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </Panel>

        <Panel title="What this panel does not do">
          <ul className="p-4 space-y-2 text-[12.5px] text-terminal-text/80 leading-relaxed">
            {[
              "It does not install a terminal, and it cannot run one on Linux. MT5 is a Windows program.",
              "It does not place orders. Trading happens in the engine, and only after you confirm a trade card.",
              "It does not claim a broker partnership. Compatibility is decided by symbol names, not by a list.",
              "It does not guess a missing symbol — an ambiguous match is reported, never picked for you.",
            ].map((line) => (
              <li key={line} className="flex gap-2">
                <span className="text-terminal-dim shrink-0">·</span><span>{line}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}
