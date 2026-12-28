"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import Guide from "./Guide";
import Mt5Terminal from "./Mt5Terminal";
import LinkAccount from "./LinkAccount";
import { Switch } from "./ThemeToggle";
import { Tip } from "./Help";
import { api } from "@/lib/api";
import { cls, money } from "@/lib/format";
import { venuePlainName } from "@/lib/plain";

/* ------------------------------------------------------------------ */
/* One place to link every account: guided wizard + full account book */
/* ------------------------------------------------------------------ */

type VenueMeta = {
  name: string;
  tagline: string;
  needs: string[];
  steps: string[];
  docs?: { label: string; url: string };
  short: boolean;
  minutes: string;
};

const VENUES: Record<string, VenueMeta> = {
  binance_spot: {
    name: "Binance — Spot",
    tagline: "Crypto you own. Buy first, sell later (no shorting).",
    needs: ["API key", "API secret", "Testnet or live choice"],
    steps: [
      "Binance → profile icon → API Management → Create API",
      "Choose “System generated” and confirm with 2FA",
      "Enable “Enable Spot & Margin Trading”",
      "Leave withdrawals OFF — the bot never moves money out",
      "Restrict access to your server's IP address",
      "Copy the key and the secret (the secret shows once)",
    ],
    docs: { label: "Binance API management", url: "https://www.binance.com/en/my/settings/api-management" },
    short: false, minutes: "2 min",
  },
  binance_futures: {
    name: "Binance — Futures (USDT-M)",
    tagline: "Crypto both ways: profit when price falls too.",
    needs: ["API key", "API secret with Futures enabled", "Leverage (1x default)"],
    steps: [
      "Same place as spot: API Management → Create API",
      "Enable “Enable Futures”",
      "Leave withdrawals OFF and whitelist your server IP",
      "Keep leverage at 1x until you understand the effect",
      "Stops are kept by Binance, not by this app",
    ],
    docs: { label: "Binance futures testnet", url: "https://testnet.binancefuture.com" },
    short: true, minutes: "3 min",
  },
  mt5: {
    name: "MetaTrader 5",
    tagline: "Forex, gold, indices — through your MT5 broker.",
    needs: ["Account number", "Password", "Server name", "Terminal path (Windows)"],
    steps: [
      "Open MT5 on the Windows machine that will run the bot",
      "Tools → Options → Expert Advisors → allow algorithmic trading",
      "Find the server name in the login dialog (e.g. ICMarkets-Demo)",
      "Use a demo account for the first weeks",
      "Terminal path is usually C:\\Program Files\\MetaTrader 5\\terminal64.exe",
    ],
    short: true, minutes: "5 min",
  },
  paper: {
    name: "Practice simulator",
    tagline: "Built in. Real bookkeeping, simulated market.",
    needs: ["Nothing at all"],
    steps: ["Pick this when you just want to watch the bot think", "Switch to a real venue whenever you like"],
    short: true, minutes: "instant",
  },
};

type Report = { ok: boolean; at: string; report: any };

const REPORT_KEY = "bomeki_account_reports";

export default function AccountsHub({ snap, onRefresh, initialTab = "list" }: {
  snap: any; onRefresh: () => void; initialTab?: "link" | "guided" | "list" | "mt5";
}) {
  const [tab, setTab] = useState<"link" | "guided" | "list" | "mt5">(initialTab);
  const [accounts, setAccounts] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [formVenue, setFormVenue] = useState<string>("");
  const [editing, setEditing] = useState<number | null>(null);
  const [busy, setBusy] = useState<string>("");
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [reports, setReports] = useState<Record<string, Report>>({});

  const [f, setF] = useState({
    label: "", api_key: "", api_secret: "", testnet: true, leverage: 1, quote_asset: "USDT",
    login: "", password: "", server: "", terminal_path: "", notes: "",
    activate: true, testAfter: true,
  });
  const set = (patch: Partial<typeof f>) => setF((prev) => ({ ...prev, ...patch }));

  const active = useMemo(() => accounts.find((a) => a.is_selected) ?? null, [accounts]);

  const refresh = useCallback(async () => {
    try {
      const rows = await api.accounts();
      setAccounts(rows);
    } catch (e: any) {
      setError(e.message || "Could not load accounts");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    try {
      const saved = localStorage.getItem(REPORT_KEY);
      if (saved) setReports(JSON.parse(saved));
    } catch { /* ignore */ }
  }, [refresh]);

  useEffect(() => {
    if (!flash) return;
    const id = setTimeout(() => setFlash(""), 4000);
    return () => clearTimeout(id);
  }, [flash]);

  const rememberReport = (id: number, report: any) => {
    const next = { ...reports, [id]: { ok: !!report?.ok, at: new Date().toISOString(), report } };
    setReports(next);
    try { localStorage.setItem(REPORT_KEY, JSON.stringify(next)); } catch { /* ignore */ }
  };

  const resetForm = (venue: string) => {
    setF({ label: "", api_key: "", api_secret: "", testnet: true, leverage: 1, quote_asset: "USDT",
           login: "", password: "", server: "", terminal_path: "", notes: "", activate: true, testAfter: true });
    setFormVenue(venue);
    setError("");
  };

  /* -------- paste convenience: "key<sep>secret" in one box -------- */
  const smartSplit = (text: string) => {
    const parts = text.split(/[\s,;:|]+/).map((s) => s.trim()).filter((s) => s.length >= 16);
    if (parts.length >= 2) set({ api_key: parts[0], api_secret: parts[1] });
    else set({ api_key: text.trim() });
  };

  /* ---------------------------- save ---------------------------- */
  const save = async () => {
    setBusy("save"); setError("");
    try {
      const body: any = {
        venue: formVenue,
        label: f.label || VENUES[formVenue]?.name || "Account",
        testnet: f.testnet, leverage: f.leverage, quote_asset: f.quote_asset,
      };
      if (formVenue.startsWith("binance")) { body.api_key = f.api_key.trim(); body.api_secret = f.api_secret.trim(); }
      if (formVenue === "mt5") {
        body.login = Number(f.login.replace(/\D/g, "")) || 0;
        body.password = f.password; body.server = f.server.trim(); body.terminal_path = f.terminal_path.trim();
      }
      const created = await api.addAccount(body);
      resetForm("");
      await refresh();

      let note = "Account linked.";
      if (f.testAfter) {
        const rep = await api.testAccount(created.id);
        rememberReport(created.id, rep);
        note = rep.ok ? "Account linked and verified." : "Account linked — the connection check failed, see details.";
      }
      if (f.activate) {
        await api.selectAccount(created.id, true);
        note += " The bot is now using it.";
      }
      await refresh();          // re-read so the new "in use" flag is accurate immediately
      setFlash(note);
      onRefresh();
    } catch (e: any) {
      setError(friendly(e.message));
    } finally {
      setBusy("");
    }
  };

  /* -------------------------- row actions -------------------------- */
  const test = async (id: number) => {
    setBusy(`test-${id}`); setError("");
    try {
      const rep = await api.testAccount(id);
      rememberReport(id, rep);
      setFlash(rep.ok ? "Connection check passed." : "Connection check failed — the details are on the card.");
    } catch (e: any) {
      setError(friendly(e.message));
    } finally { setBusy(""); }
  };

  const activate = async (id: number) => {
    setBusy(`use-${id}`); setError("");
    try {
      await api.selectAccount(id, true);
      await refresh(); onRefresh();
      setFlash("The bot is now using this account.");
    } catch (e: any) { setError(friendly(e.message)); } finally { setBusy(""); }
  };

  const remove = async (id: number) => {
    const target = accounts.find((a) => a.id === id);
    if (target?.is_selected) {
      setError("This account is running the bot. Switch to another account (or the practice simulator) first, then remove it.");
      return;
    }
    setBusy(`del-${id}`); setError("");
    try {
      await api.deleteAccount(id);
      await refresh(); onRefresh();
      setFlash("Account removed.");
    } catch (e: any) { setError(friendly(e.message)); } finally { setBusy(""); }
  };

  const saveEdit = async (id: number, patch: any) => {
    setBusy(`edit-${id}`); setError("");
    try {
      await api.updateAccount(id, patch);
      await refresh(); onRefresh();
      setEditing(null);
      setFlash("Changes saved.");
    } catch (e: any) { setError(friendly(e.message)); } finally { setBusy(""); }
  };

  /* ------------------------------ view ------------------------------ */
  return (
    <div className="max-w-5xl mx-auto space-y-3 pb-10">
      <header className="flex flex-wrap items-center gap-3">
        <div className="min-w-0">
          <h1 className="text-[17px] font-semibold tracking-tight">Your accounts</h1>
          <p className="text-[12.5px] text-terminal-dim leading-relaxed">
            Link Binance or MetaTrader 5 once. Keys are encrypted on your server and never shown again.
          </p>
        </div>
        <div className="ml-auto flex rounded-lg border border-terminal-line p-0.5">
          {([["link", "Link account"], ["list", "All accounts"], ["guided", "Guided setup"], ["mt5", "MT5 terminal"]] as const).map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)}
              className={cls("px-3 py-1.5 rounded-md text-[12px] font-semibold border transition-colors",
                tab === id ? "border-terminal-accent/50 tint-accent text-terminal-accent"
                           : "border-transparent text-terminal-dim hover:text-terminal-text")}>
              {label}
            </button>
          ))}
        </div>
      </header>

      {flash && (
        <div className="rounded-lg border border-terminal-accent/40 tint-accent px-3 py-2 text-[12.5px] text-terminal-accent">
          {flash}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-terminal-red/40 tint-red px-3 py-2 text-[12.5px] text-terminal-red">
          {error}
        </div>
      )}

      {tab === "link" ? (
        <LinkAccount onLinked={() => { refresh(); onRefresh(); }} />
      ) : tab === "mt5" ? (
        <Mt5Terminal snap={snap} onRefresh={() => { refresh(); onRefresh(); }} />
      ) : tab === "guided" ? (
        <Guide snap={snap} onRefresh={() => { refresh(); onRefresh(); }} onHome={() => setTab("list")} />
      ) : (
        <>
          <RunningOn active={active} snap={snap} />

          {/* venue tiles */}
          <section className="panel p-3.5 space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <h2 className="text-[13px] font-semibold">Link an account</h2>
              <span className="text-[11.5px] text-terminal-dim">
                {formVenue ? `Step 2 — fill in the details for ${VENUES[formVenue]?.name}` : "Step 1 — where do you trade?"}
              </span>
            </div>

            <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
              {Object.entries(VENUES).filter(([id]) => id !== "paper" || true).map(([id, meta]) => {
                const on = formVenue === id;
                const linked = accounts.filter((a) => a.venue === id && !a.system_default).length;
                return (
                  <button key={id} onClick={() => resetForm(id)}
                    className={cls("text-left rounded-xl border p-3 transition-colors",
                      on ? "border-terminal-accent tint-accent" : "border-terminal-line hover:border-terminal-dim bg-terminal-panel2/40")}>
                    <div className="flex items-start justify-between gap-1">
                      <span className="text-[12.5px] font-bold leading-snug">{meta.name}</span>
                      {linked > 0 && <span className="text-[9.5px] font-bold uppercase tracking-wider text-terminal-accent">{linked} linked</span>}
                    </div>
                    <div className="text-[11.5px] text-terminal-dim leading-snug mt-1">{meta.tagline}</div>
                    <div className="text-[10.5px] text-terminal-dim mt-1.5">
                      {meta.minutes} · {meta.short ? "long & short" : "buy only"}
                    </div>
                  </button>
                );
              })}
            </div>

            {formVenue && (
              <div className="grid grid-cols-1 lg:grid-cols-5 gap-3 pt-1">
                {/* ---- form ---- */}
                <div className="lg:col-span-3 space-y-3">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    <Field label="Name this account" hint="Only you see this. e.g. “Binance testnet”"
                      value={f.label} onChange={(v) => set({ label: v })} placeholder={VENUES[formVenue]?.name} />
                    {formVenue.startsWith("binance") && (
                      <label className="block">
                        <span className="text-[12px] font-semibold">Quote currency</span>
                        <span className="block text-[11px] text-terminal-dim mb-1">What you buy the coin with</span>
                        <select value={f.quote_asset} onChange={(e) => set({ quote_asset: e.target.value })}
                          className="w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm">
                          {["USDT", "USDC", "FDUSD", "BTC"].map((q) => <option key={q} value={q}>{q}</option>)}
                        </select>
                      </label>
                    )}
                    {formVenue === "mt5" && (
                      <Field label="Account number" hint="The MT5 login, digits only"
                        value={f.login} onChange={(v) => set({ login: v })} placeholder="51234567" />
                    )}
                  </div>

                  {formVenue.startsWith("binance") && (
                    <>
                      <label className="block">
                        <span className="text-[12px] font-semibold">Paste key + secret together</span>
                        <span className="block text-[11px] text-terminal-dim mb-1">
                          Optional shortcut: paste both, separated by a space or a new line — they are split for you.
                        </span>
                        <textarea rows={2} placeholder="xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy"
                          onChange={(e) => smartSplit(e.target.value)}
                          className="w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2 text-[12px] font-mono outline-none focus:border-terminal-accent/60" />
                      </label>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                        <Field label="API key" value={f.api_key} onChange={(v) => set({ api_key: v })} placeholder="64 characters" mono />
                        <Field label="API secret" value={f.api_secret} onChange={(v) => set({ api_secret: v })} placeholder="64 characters" mono secret />
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <Switch checked={f.testnet} onChange={(v) => set({ testnet: v })}
                          label="Use testnet (practice money)" hint="Recommended for the first week: free coins, same API." />
                        {formVenue === "binance_futures" && (
                          <label className="flex items-center gap-2 text-[12.5px]">
                            <span className="font-semibold">Leverage</span>
                            <select value={f.leverage} onChange={(e) => set({ leverage: Number(e.target.value) })}
                              className="bg-terminal-bg border border-terminal-line rounded-lg px-2 py-1.5 text-[12.5px]">
                              {[1, 2, 3, 5, 10].map((l) => <option key={l} value={l}>{l}x{l === 1 ? " — no borrowing" : ""}</option>)}
                            </select>
                          </label>
                        )}
                      </div>
                      <p className="text-[11.5px] text-terminal-dim leading-relaxed">
                        No keys yet? Save with both boxes empty and the bot will watch <b>real Binance prices with
                        practice money</b> — a completely safe way to see how it behaves.
                      </p>
                    </>
                  )}

                  {formVenue === "mt5" && (
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <Field label="Password" value={f.password} onChange={(v) => set({ password: v })} placeholder="MT5 password" secret />
                      <Field label="Server" value={f.server} onChange={(v) => set({ server: v })} placeholder="ICMarkets-Demo" />
                      <div className="sm:col-span-2">
                        <Field label="Terminal path (Windows)" hint="Where terminal64.exe lives on the trading server"
                          value={f.terminal_path} onChange={(v) => set({ terminal_path: v })}
                          placeholder="C:\Program Files\MetaTrader 5\terminal64.exe" />
                      </div>
                    </div>
                  )}

                  {formVenue === "paper" && (
                    <div className="rounded-lg border border-terminal-line bg-terminal-panel2/50 p-3 text-[12.5px] text-terminal-text/85 leading-relaxed">
                      Nothing to enter. The simulator is built in and always available — perfect for a first look.
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <Switch checked={f.testAfter} onChange={(v) => set({ testAfter: v })}
                      label="Check the connection after saving" hint="One real request; no orders are placed." />
                    <Switch checked={f.activate} onChange={(v) => set({ activate: v })}
                      label="Use it right away" hint="Points the engine at this account and restarts it." />
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <button onClick={save} disabled={busy === "save"}
                      className="px-4 py-2.5 rounded-lg solid-accent text-[13px] font-bold disabled:opacity-50">
                      {busy === "save" ? "Linking…" : "Link this account"}
                    </button>
                    <button onClick={() => resetForm("")} className="px-3 py-2.5 rounded-lg border border-terminal-line text-[12.5px] font-semibold text-terminal-dim hover:text-terminal-text hover:border-terminal-dim">
                      cancel
                    </button>
                  </div>
                </div>

                {/* ---- what you need ---- */}
                <aside className="lg:col-span-2 space-y-2">
                  <div className="panel p-3.5">
                    <h3 className="text-[12px] font-bold uppercase tracking-wider text-terminal-dim">What you need</h3>
                    <ul className="mt-2 space-y-1.5">
                      {VENUES[formVenue]?.needs.map((n) => (
                        <li key={n} className="text-[12.5px] flex gap-2">
                          <span className="text-terminal-accent">✓</span>{n}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div className="panel p-3.5">
                    <h3 className="text-[12px] font-bold uppercase tracking-wider text-terminal-dim">
                      Where to find it · {VENUES[formVenue]?.minutes}
                    </h3>
                    <ol className="mt-2 space-y-1.5 list-decimal list-inside">
                      {VENUES[formVenue]?.steps.map((s) => (
                        <li key={s} className="text-[12.5px] leading-relaxed text-terminal-text/85">{s}</li>
                      ))}
                    </ol>
                    {VENUES[formVenue]?.docs && (
                      <p className="mt-2 text-[11.5px] text-terminal-dim break-all">
                        {VENUES[formVenue]?.docs!.label}: {VENUES[formVenue]?.docs!.url}
                      </p>
                    )}
                    <p className="mt-2.5 text-[11.5px] leading-relaxed text-terminal-amber">
                      Never enable withdrawals on a bot key. A key that can withdraw is a key that can be stolen.
                    </p>
                  </div>
                </aside>
              </div>
            )}
          </section>

          {/* ------------------------- linked accounts ------------------------- */}
          <section className="space-y-2">
            <div className="flex items-center justify-between">
              <h2 className="text-[13px] font-semibold">Linked accounts</h2>
              <span className="text-[11.5px] text-terminal-dim">{accounts.length} total</span>
            </div>

            {loading && <div className="panel p-4 text-[12.5px] text-terminal-dim">Loading accounts…</div>}

            {!loading && accounts.length === 0 && (
              <div className="panel p-6 text-center text-[12.5px] text-terminal-dim">
                Nothing linked yet. Pick a venue above; the practice simulator needs no details at all.
              </div>
            )}

            {accounts.map((a) => (
              <AccountCard key={a.id} account={a} report={reports[a.id]} busy={busy}
                editing={editing === a.id}
                onEdit={() => setEditing(a.id)} onCancelEdit={() => setEditing(null)}
                onSaveEdit={(patch) => saveEdit(a.id, patch)}
                onTest={() => test(a.id)} onActivate={() => activate(a.id)} onDelete={() => remove(a.id)} />
            ))}
          </section>

          <p className="text-[11.5px] text-terminal-dim leading-relaxed px-1">
            Security: credentials are encrypted with Fernet using a key derived from <code>SECRET_KEY</code>, are
            never returned by the API, and every add / change / test / removal is written to the audit log.
          </p>
        </>
      )}
    </div>
  );
}

/* ------------------------------ pieces ------------------------------ */

function RunningOn({ active, snap }: { active: any; snap: any }) {
  const venue = active?.venue ?? snap?.account_record?.venue ?? "paper";
  const live = snap?.mode === "live";
  return (
    <section className={cls("rounded-xl border p-3.5 flex flex-wrap items-center gap-3",
      live ? "border-terminal-red/40 tint-red" : "border-terminal-blue/30 tint-blue")}>
      <div className="min-w-0">
        <div className="text-[11px] font-bold uppercase tracking-wider text-terminal-dim">The bot is running on</div>
        <div className="text-[14px] font-semibold mt-0.5">
          {active ? active.label : "Practice simulator (built-in)"}
          <span className="text-terminal-dim font-normal"> · {venuePlainName(venue)}</span>
        </div>
        <div className="text-[11.5px] text-terminal-dim mt-0.5">
          {live ? "Live orders — real money" : "Practice money — nothing can reach your real account"}
          {active?.testnet && active.venue?.startsWith("binance") ? " · testnet" : ""}
        </div>
      </div>
      <div className="ml-auto flex gap-2 text-[11.5px]">
        <span className="px-2 py-1 rounded border border-terminal-line text-terminal-dim">
          risk per trade {((snap?.risk?.risk_per_trade_pct ?? 0.25)).toFixed(2)}%
        </span>
        <span className="px-2 py-1 rounded border border-terminal-line text-terminal-dim">
          equity {money(snap?.account?.equity ?? 0)}
        </span>
      </div>
    </section>
  );
}

function AccountCard({ account: a, report, busy, editing, onEdit, onCancelEdit, onSaveEdit, onTest, onActivate, onDelete }: {
  account: any; report?: Report; busy: string; editing: boolean;
  onEdit: () => void; onCancelEdit: () => void; onSaveEdit: (patch: any) => void;
  onTest: () => void; onActivate: () => void; onDelete: () => void;
}) {
  const [label, setLabel] = useState(a.label);
  const [testnet, setTestnet] = useState(!!a.testnet);
  const [leverage, setLeverage] = useState(a.leverage ?? 1);
  const isBinance = String(a.venue).startsWith("binance");
  const system = !!a.system_default;
  const meta = VENUES[a.venue];

  const when = report ? new Date(report.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "";

  return (
    <article className="panel">
      <div className="p-3.5 flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            {editing ? (
              <input value={label} onChange={(e) => setLabel(e.target.value)}
                className="bg-terminal-bg border border-terminal-line rounded px-2 py-1 text-[13px] font-semibold w-52" />
            ) : (
              <h3 className="text-[13.5px] font-semibold">{a.label}</h3>
            )}
            <span className="px-1.5 py-0.5 rounded border border-terminal-line text-[9.5px] font-bold uppercase tracking-wider text-terminal-dim">
              {meta?.name ?? venuePlainName(a.venue)}
            </span>
            {a.is_selected && <span className="px-1.5 py-0.5 rounded border border-terminal-accent/40 tint-accent text-[9.5px] font-bold uppercase tracking-wider text-terminal-accent">in use</span>}
            {isBinance && (a.testnet
              ? <span className="px-1.5 py-0.5 rounded border border-terminal-blue/40 text-[9.5px] font-bold uppercase tracking-wider text-terminal-blue">testnet</span>
              : <span className="px-1.5 py-0.5 rounded border border-terminal-red/40 text-[9.5px] font-bold uppercase tracking-wider text-terminal-red">live keys</span>)}
            {a.account_type === "data_only" && <span className="px-1.5 py-0.5 rounded border border-terminal-amber/40 text-[9.5px] font-bold uppercase tracking-wider text-terminal-amber">prices only</span>}
          </div>

          <dl className="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-1.5 text-[11.5px]">
            <Info k="Credentials" v={a.credential_hint} />
            <Info k="Can trade" v={a.short_selling ? "buy & sell" : "buy only (spot)"} />
            {isBinance && <Info k="Quote" v={a.quote_asset} />}
            {a.venue === "binance_futures" && <Info k="Leverage" v={`${a.leverage}x`} />}
            {a.venue === "mt5" && <Info k="Server" v={a.server || "—"} />}
            {a.venue === "mt5" && <Info k="Login" v={a.login ? `••••${String(a.login).slice(-4)}` : "—"} />}
            <Info k="Last check" v={report ? `${report.ok ? "passed" : "failed"} · ${when}` : "not yet"} />
          </dl>

          {report && (
            <div className={cls("mt-2.5 rounded-lg border px-2.5 py-2 text-[11.5px] leading-relaxed",
              report.ok ? "border-terminal-accent/40 tint-accent text-terminal-text/85"
                        : "border-terminal-red/40 tint-red text-terminal-text/85")}>
              {report.ok ? (
                <>✓ Connected{report.report?.equity !== undefined ? ` — ${money(report.report.equity)} ${report.report.currency ?? ""}` : ""}
                  {report.report?.public_data_only ? " · prices only (no keys)" : ""}
                  {report.report?.withdrawal_permission ? " · ⚠ this key can withdraw" : ""}</>
              ) : (
                <>
                  ✕ {report.report?.error ? String(report.report.error).slice(0, 160) : "could not connect"}
                  {report.report?.hint && <div className="text-terminal-amber mt-1">→ {report.report.hint}</div>}
                </>
              )}
            </div>
          )}

          {editing && (
            <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-3 gap-2 items-end">
              {a.venue === "binance_futures" && (
                <label className="text-[11.5px]">
                  <span className="block font-semibold mb-1">Leverage</span>
                  <select value={leverage} onChange={(e) => setLeverage(Number(e.target.value))}
                    className="w-full bg-terminal-bg border border-terminal-line rounded px-2 py-1.5">
                    {[1, 2, 3, 5, 10].map((l) => <option key={l} value={l}>{l}x</option>)}
                  </select>
                </label>
              )}
              {isBinance && (
                <label className="flex items-center gap-2 text-[11.5px] mb-1">
                  <input type="checkbox" checked={testnet} onChange={(e) => setTestnet(e.target.checked)} className="accent-[rgb(var(--t-accent))]" />
                  testnet
                </label>
              )}
              <div className="flex gap-2">
                <button onClick={() => onSaveEdit({ label, testnet, leverage })}
                  className="px-2.5 py-1.5 rounded solid-accent text-[11.5px] font-bold">save</button>
                <button onClick={onCancelEdit} className="px-2.5 py-1.5 rounded border border-terminal-line text-[11.5px] text-terminal-dim">cancel</button>
              </div>
            </div>
          )}
        </div>

        <div className="flex flex-wrap gap-1.5">
          <button onClick={onTest} disabled={busy === `test-${a.id}`}
            className="px-2.5 py-1.5 rounded-lg border border-terminal-line text-[11.5px] font-semibold text-terminal-dim hover:text-terminal-text hover:border-terminal-dim disabled:opacity-50">
            {busy === `test-${a.id}` ? "checking…" : "test"}
          </button>
          {!a.is_selected && (
            <button onClick={onActivate} disabled={busy === `use-${a.id}`}
              className="px-2.5 py-1.5 rounded-lg solid-accent text-[11.5px] font-bold disabled:opacity-50">
              {busy === `use-${a.id}` ? "starting…" : "use this"}
            </button>
          )}
          {!editing && !system && (
            <button onClick={onEdit} className="px-2.5 py-1.5 rounded-lg border border-terminal-line text-[11.5px] font-semibold text-terminal-dim hover:text-terminal-text hover:border-terminal-dim">edit</button>
          )}
          {!system && (
            <button onClick={onDelete} disabled={busy === `del-${a.id}` || a.is_selected}
              title={a.is_selected ? "Switch to another account before removing this one" : "Remove"}
              className="px-2.5 py-1.5 rounded-lg border border-terminal-red/40 text-[11.5px] font-semibold text-terminal-red hover:bg-terminal-red/10 disabled:opacity-40">
              remove
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

function Info({ k, v }: { k: string; v: any }) {
  return (
    <div>
      <dt className="text-terminal-dim text-[10.5px] uppercase tracking-wider">{k}</dt>
      <dd className="font-semibold truncate" title={String(v)}>{v}</dd>
    </div>
  );
}

function Field({ label, value, onChange, placeholder, hint, mono, secret }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string;
  hint?: string; mono?: boolean; secret?: boolean;
}) {
  return (
    <label className="block">
      <span className="text-[12px] font-semibold">{label}</span>
      {hint && <span className="block text-[11px] text-terminal-dim mb-1">{hint}</span>}
      <input type={secret ? "password" : "text"} value={value} onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder} autoComplete="off" spellCheck={false}
        className={cls("w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60",
          mono && "font-mono text-[12px]")} />
    </label>
  );
}

function friendly(msg: string) {
  if (/BOTH api_key/i.test(msg)) return "Enter both the key and the secret, or leave both empty for prices-only mode.";
  if (/login and server are required/i.test(msg)) return "MetaTrader 5 needs the account number and the server name.";
  if (/409/.test(msg)) return "That account is in use — switch the bot to another account before removing it.";
  return msg;
}
