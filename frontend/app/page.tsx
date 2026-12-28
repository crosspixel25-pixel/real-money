"use client";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Login from "@/components/Login";
import Header from "@/components/Header";
import Overview from "@/components/Overview";
import Markets from "@/components/Markets";
import Analysis from "@/components/Analysis";
import Signals from "@/components/Signals";
import Performance from "@/components/Performance";
import Settings from "@/components/Settings";
import BacktestPanel from "@/components/BacktestPanel";
import StrategyPanel from "@/components/StrategyPanel";
import AccountsHub from "@/components/AccountsHub";
import Confirm, { ConfirmSpec } from "@/components/Confirm";
import { api, getToken, setToken } from "@/lib/api";
import { cls } from "@/lib/format";
import { venuePlainName } from "@/lib/plain";

const TABS = [
  { id: "home", label: "Home", simpleLabel: "Home" },
  { id: "setup", label: "Accounts", simpleLabel: "Set up" },
  { id: "strategy", label: "Strategy", simpleLabel: "Strategy" },
  { id: "markets", label: "Markets", simpleLabel: "Markets" },
  { id: "analysis", label: "Analysis", simpleLabel: "Analysis" },
  { id: "signals", label: "Signals", simpleLabel: "Trades" },
  { id: "performance", label: "Performance", simpleLabel: "Results" },
  { id: "backtest", label: "Backtest", simpleLabel: "Test ideas" },
  { id: "settings", label: "Settings", simpleLabel: "Settings" },
] as const;
type Tab = typeof TABS[number]["id"];

export default function Page() {
  const [authed, setAuthed] = useState<boolean | null>(null);
  const [snap, setSnap] = useState<any>(null);
  const [tab, setTab] = useState<Tab>("home");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [demo, setDemo] = useState<{ email: string; password: string } | undefined>();
  const [simple, setSimple] = useState(true);
  const [confirm, setConfirm] = useState<ConfirmSpec | null>(null);
  const [accounts, setAccounts] = useState<any[]>([]);
  const [onboarded, setOnboarded] = useState<boolean | null>(null);
  const timer = useRef<any>(null);

  const load = useCallback(async () => {
    try {
      const s = await api.dashboard();
      setSnap(s); setError("");
    } catch (e: any) {
      if (e.status === 401) { setToken(null); setAuthed(false); }
      else setError(e.message);
    }
  }, []);

  const loadAccounts = useCallback(async () => {
    try {
      const rows = await api.accounts();
      setAccounts(rows);
      // "onboarded" = the user has deliberately chosen a venue that needs credentials,
      // or has started the engine more than once. A brand-new login lands on the guide.
      const chosen = rows.some((a: any) => !a.system_default && a.venue !== "paper");
      setOnboarded((prev) => prev ?? chosen);
    } catch { /* the guide still works without this */ }
  }, []);

  useEffect(() => {
    setDemo({ email: process.env.NEXT_PUBLIC_DEMO_EMAIL ?? "demo@bomeki.ai",
              password: process.env.NEXT_PUBLIC_DEMO_PASSWORD ?? "demo-password-123" });
    setAuthed(!!getToken());
    const saved = window.localStorage.getItem("bomeki_view");
    if (saved === "pro") setSimple(false);
  }, []);

  useEffect(() => {
    if (!authed) return;
    load(); loadAccounts();
    timer.current = setInterval(load, 4000);
    return () => clearInterval(timer.current);
  }, [authed, load, loadAccounts]);

  const toggleView = () => {
    setSimple((s) => {
      window.localStorage.setItem("bomeki_view", s ? "pro" : "simple");
      return !s;
    });
  };

  async function action(fn: () => Promise<any>) {
    setBusy(true);
    try { await fn(); await load(); } catch (e: any) { setError(e.message); } finally { setBusy(false); }
  }

  const startBot = () => action(() => api.start({}));
  const stopBot = () => action(() => api.stop());

  const askCloseAll = () => setConfirm({
    title: "Close every open trade?",
    body: "The bot will send a market order to close each open trade right now, at whatever price the market gives. "
        + "Any profit or loss on them becomes final. New trades can be opened again afterwards.",
    confirmLabel: "Yes, close them all",
    onConfirm: () => action(() => api.closeAll()),
  });

  const askEmergency = () => setConfirm({
    title: "Stop everything?",
    body: "This switches on the emergency brake: no new trade will be opened until you switch it off in Settings. "
        + "Open trades stay open and keep their stop-loss protection.",
    confirmLabel: "Yes, stop everything",
    onConfirm: () => action(() => api.emergencyStop()),
  });

  const newUser = useMemo(() => onboarded === false, [onboarded]);

  if (authed === null) return <div className="min-h-screen grid place-items-center text-terminal-dim text-sm">Loading…</div>;
  if (!authed) return <Login onAuthed={() => setAuthed(true)} demo={demo} />;

  return (
    <div className="min-h-screen flex flex-col">
      <Header snap={snap} busy={busy} simple={simple} onToggleView={toggleView}
        onCycle={() => action(() => api.cycle())}
        onEmergency={askEmergency}
        onCloseAll={askCloseAll}
        onSuspend={() => action(() => api.suspend())}
        onResume={() => action(() => api.resume())}
        onLogout={() => { setToken(null); setAuthed(false); }} />

      {/* the safety story, always visible, in plain words */}
      {snap && (
        <div className={cls("px-3 sm:px-5 py-2 text-[11.5px] leading-relaxed border-b flex flex-wrap gap-x-3 gap-y-1 items-center",
          snap.mode === "live" ? "bg-terminal-red/10 border-terminal-red/25 text-terminal-red"
                               : "bg-terminal-panel/60 border-terminal-line text-terminal-dim")}>
          <span className={cls("pill text-[10.5px] font-semibold",
            snap.mode === "live" ? "pill-sell" : "pill-flat text-terminal-text/80")}>
            {snap.mode === "live" ? "LIVE — real money" : "Practice — no real money"}
          </span>
          <span className="text-terminal-text/65">
            {snap.mode === "live"
              ? "Orders are real. Every trade carries a stop-loss; the daily limit stops trading if you lose too much in one day."
              : "Prices and fills are simulated or read-only. Nothing can reach your real account in this mode."}
          </span>
          <span className="text-terminal-text/50">
            {venuePlainName(accounts.find((a) => a.is_selected)?.venue ?? snap.account_record?.venue)}
          </span>
        </div>
      )}

      {snap?.simulated && !simple && (
        <div className="bg-terminal-amber/10 border-b border-terminal-amber/30 px-4 py-1 text-[10px] uppercase tracking-[0.18em] text-terminal-amber">
          simulated data source — no MetaTrader 5 terminal on this host; fills are simulated
        </div>
      )}
      {error && <div className="bg-terminal-red/10 border-b border-terminal-red/30 px-4 py-1.5 text-[11.5px] text-terminal-red">{error}</div>}

      <nav className="px-2 sm:px-5 flex gap-0.5 sm:gap-1 border-b border-terminal-line overflow-x-auto">
        {TABS.map((t) => (
          <button key={t.id} onClick={() => setTab(t.id)}
            className={cls("px-3 py-2.5 text-[12.5px] whitespace-nowrap font-medium border-b-2 -mb-px transition-colors",
              tab === t.id ? "border-terminal-text text-terminal-text" : "border-transparent text-terminal-dim hover:text-terminal-text")}>
            {simple ? t.simpleLabel : t.label}
            {t.id === "setup" && newUser && <span className="ml-1.5 inline-block w-1.5 h-1.5 rounded-full bg-terminal-amber align-middle" />}
          </button>
        ))}
        <div className="ml-auto hidden md:flex items-center gap-3 text-[10.5px] text-terminal-dim num pb-1 pl-3">
          {!simple && <><span>session {snap?.session ?? "—"}</span><span>cycle {snap?.cycle ?? 0}</span></>}
          <span>{snap?.server_time ? new Date(snap.server_time).toLocaleTimeString() : ""}</span>
        </div>
      </nav>

      <main className="flex-1 p-3 sm:p-5 min-h-0">
        {!snap ? <div className="text-terminal-dim text-sm p-4">Connecting to the engine…</div> : (
          <>
            {tab === "home" && newUser && (
              <WelcomeBanner onSetup={() => setTab("setup")} onSkip={() => setOnboarded(true)} />
            )}
            {tab === "home" && (
              <Overview snap={snap} simple={simple} busy={busy}
                onStart={startBot} onStop={stopBot} onScan={() => action(() => api.cycle())} />
            )}
            {tab === "setup" && (
              <AccountsHub snap={snap} initialTab={newUser ? "guided" : "list"}
                onRefresh={() => { load(); loadAccounts(); }} />
            )}
            {tab === "strategy" && <StrategyPanel simple={simple} />}
            {tab === "markets" && <Markets snap={snap} />}
            {tab === "analysis" && <Analysis snap={snap} />}
            {tab === "signals" && <Signals snap={snap} />}
            {tab === "performance" && <Performance snap={snap} />}
            {tab === "backtest" && <BacktestPanel />}
            {tab === "settings" && <Settings snap={snap} onRefresh={load} />}
          </>
        )}
      </main>

      <footer className="border-t border-terminal-line px-3 sm:px-5 py-2 text-[10.5px] text-terminal-dim flex flex-wrap gap-x-4 gap-y-1">
        <span>Trading involves substantial risk of loss. Past performance is not indicative of future results.</span>
        <span className="ml-auto">{snap?.broker ?? "—"} · {snap?.data_source ?? "—"} · v1.0.0</span>
      </footer>

      <Confirm spec={confirm} onClose={() => setConfirm(null)} />
    </div>
  );
}

function WelcomeBanner({ onSetup, onSkip }: { onSetup: () => void; onSkip: () => void }) {
  return (
    <section className="mb-3 rounded-xl border border-terminal-accent/40 bg-terminal-accent/[0.07] p-4">
      <div className="flex flex-col sm:flex-row sm:items-center gap-3">
        <div className="flex-1">
          <h2 className="text-[15px] font-semibold">Welcome. Let's connect your account.</h2>
          <p className="text-[13px] text-terminal-text/80 mt-1 leading-relaxed">
            Right now the bot is practising with fake money — it cannot touch your account. When you are ready,
            a three-minute setup connects Binance or MetaTrader 5.
          </p>
        </div>
        <div className="flex gap-2 shrink-0">
          <button onClick={onSetup} className="px-4 py-2.5 rounded-lg solid-accent text-[13px] font-bold hover:brightness-110">
            Start setup
          </button>
          <button onClick={onSkip} className="px-3 py-2.5 rounded-lg border border-terminal-line text-[12px] text-terminal-dim hover:text-terminal-text hover:border-terminal-dim">
            Just look around
          </button>
        </div>
      </div>
    </section>
  );
}
