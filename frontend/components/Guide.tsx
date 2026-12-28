"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cls, money } from "@/lib/format";
import { Tip } from "./Help";

/* ------------------------------------------------------------------ */
/* Guided setup: four questions, big buttons, no jargon on the surface */
/* ------------------------------------------------------------------ */

type Step = "where" | "details" | "check" | "start";

const STEPS: { id: Step; label: string }[] = [
  { id: "where", label: "Where you trade" },
  { id: "details", label: "Your access" },
  { id: "check", label: "Connection check" },
  { id: "start", label: "Start" },
];

type Choice = {
  venue: string;
  title: string;
  subtitle: string;
  bullets: string[];
  badge?: { text: string; tone: "pos" | "amber" | "blue" | "dim" };
  needsKeys: boolean;
};

const CHOICES: Choice[] = [
  {
    venue: "paper", title: "Practise with fake money",
    subtitle: "The safest first step. Nothing is sent anywhere.",
    bullets: ["Simulated prices and fills", "Feels exactly like the real thing", "Come back here any time to connect real accounts"],
    badge: { text: "recommended first", tone: "pos" }, needsKeys: false,
  },
  {
    venue: "binance_spot", title: "Binance — buy and sell what you own",
    subtitle: "Crypto. You can only go long (buy first, sell later).",
    bullets: ["Real market prices, 24 hours a day", "Every trade gets an automatic stop-loss", "Each order needs to be at least $5 in value"],
    badge: { text: "most popular", tone: "blue" }, needsKeys: true,
  },
  {
    venue: "binance_futures", title: "Binance Futures",
    subtitle: "Crypto with the option to profit when prices fall.",
    bullets: ["Can go long or short", "Leverage stays at 1x unless you change it", "Stops are held by Binance, not by this app"],
    badge: { text: "advanced", tone: "amber" }, needsKeys: true,
  },
  {
    venue: "mt5", title: "MetaTrader 5",
    subtitle: "Forex, gold and indices through your MT5 broker.",
    bullets: ["Needs a Windows computer running MT5", "Login, password and server from your broker", "Demo account strongly advised first"],
    badge: { text: "windows only", tone: "dim" }, needsKeys: true,
  },
];

const CHECK_LABEL: Record<string, string> = {
  "ping": "Reached the exchange",
  "exchange info": "Read the list of tradable markets",
  "account read": "Read your account balance",
  "futures account read": "Read your futures account",
};

export default function Guide({ snap, onRefresh, onHome }: {
  snap: any; onRefresh: () => void; onHome: () => void;
}) {
  const [step, setStep] = useState<Step>("where");
  const [venue, setVenue] = useState<string>("paper");
  const [label, setLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [testnet, setTestnet] = useState(true);
  const [leverage, setLeverage] = useState(1);
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [server, setServer] = useState("");
  const [terminalPath, setTerminalPath] = useState("");
  const [showHelp, setShowHelp] = useState(false);
  const [keyTest, setKeyTest] = useState<any>(null);
  const [testing, setTesting] = useState(false);

  const [busy, setBusy] = useState<"" | "save" | "test" | "start">("");
  const [error, setError] = useState("");
  const [accountId, setAccountId] = useState<number | null>(null);
  const [report, setReport] = useState<any>(null);
  const [done, setDone] = useState(false);

  const choice = useMemo(() => CHOICES.find((c) => c.venue === venue) ?? CHOICES[0], [venue]);

  /* ---------------- save ---------------- */
  const save = useCallback(async () => {
    setBusy("save"); setError("");
    try {
      const body: any = { venue, label: label || choice.title, testnet, leverage };
      if (venue.startsWith("binance")) {
        body.api_key = apiKey.trim();
        body.api_secret = apiSecret.trim();
      }
      if (venue === "mt5") {
        body.login = Number(login.replace(/\D/g, "")) || 0;
        body.password = password;
        body.server = server.trim();
        body.terminal_path = terminalPath.trim();
      }
      const acct = await api.addAccount(body);
      setAccountId(acct.id);
      onRefresh();
      setStep("check");
      return acct.id as number;
    } catch (e: any) {
      setError(e.message || "Could not save the account details.");
      return null;
    } finally {
      setBusy("");
    }
  }, [venue, label, choice.title, testnet, leverage, apiKey, apiSecret, login, password, server, terminalPath, onRefresh]);

  /* ---------------- test the keys before saving anything ---------------- */
  const testKeys = useCallback(async () => {
    setTesting(true); setKeyTest(null); setError("");
    try {
      const r = await api.checkKeys({ venue, api_key: apiKey.trim(), api_secret: apiSecret.trim(), testnet, leverage });
      setKeyTest(r);
    } catch (e: any) {
      setKeyTest({ ok: false, error: e.message, hint: "The server could not run the check." });
    } finally {
      setTesting(false);
    }
  }, [venue, apiKey, apiSecret, testnet, leverage]);

  /* ---------------- symbol names (MT5 only) ---------------- */
  const [symbols, setSymbols] = useState<any>(null);
  const [symbolBusy, setSymbolBusy] = useState(false);
  const checkSymbols = useCallback(async () => {
    if (!accountId) return;
    setSymbolBusy(true);
    try {
      setSymbols(await api.symbolMap(accountId));
    } catch (e: any) {
      setSymbols({ ok: false, detail: e.message });
    } finally {
      setSymbolBusy(false);
    }
  }, [accountId]);

  /* ---------------- test ---------------- */
  const runTest = useCallback(async (id: number) => {
    setBusy("test"); setError(""); setReport(null);
    try {
      const r = await api.testAccount(id);
      setReport(r);
    } catch (e: any) {
      setReport({ ok: false, error: e.message || "The check itself failed to run." });
    } finally {
      setBusy("");
    }
  }, []);

  useEffect(() => {
    if (step === "check" && accountId && !report && !busy) void runTest(accountId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, accountId]);

  /* ---------------- start ---------------- */
  const start = useCallback(async () => {
    if (!accountId) { onRefresh(); onHome(); return; }
    setBusy("start"); setError("");
    try {
      await api.selectAccount(accountId, true);
      setDone(true);
      onRefresh();
    } catch (e: any) {
      setError(e.message || "The bot could not start on that account.");
    } finally {
      setBusy("");
    }
  }, [accountId, onRefresh, onHome]);

  const stepIndex = STEPS.findIndex((s) => s.id === step);

  return (
    <div className="max-w-4xl mx-auto space-y-4 pb-10">
      <Progress stepIndex={stepIndex} />

      {step === "where" && (
        <section className="panel p-5 space-y-4">
          <header>
            <h1 className="text-xl font-semibold tracking-tight">Let's get you set up</h1>
            <p className="text-[13px] text-terminal-dim mt-1 leading-relaxed">
              Four short steps. Nothing is traded until you say so, and you can stop at any point.
            </p>
          </header>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {CHOICES.map((c) => {
              const active = venue === c.venue;
              return (
                <button key={c.venue} onClick={() => setVenue(c.venue)}
                  className={cls("text-left rounded-xl border p-4 transition-colors",
                    active ? "border-terminal-accent bg-terminal-accent/10" : "border-terminal-line hover:border-terminal-dim bg-terminal-panel2/40")}>
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-[15px] font-semibold leading-snug">{c.title}</div>
                      <div className="text-[12px] text-terminal-text/70 mt-0.5 leading-relaxed">{c.subtitle}</div>
                    </div>
                    {c.badge && (
                      <span className={cls("shrink-0 px-1.5 py-0.5 rounded border text-[9px] font-bold uppercase tracking-wider",
                        c.badge.tone === "pos" && "border-terminal-accent/40 text-terminal-accent bg-terminal-accent/10",
                        c.badge.tone === "blue" && "border-terminal-blue/40 text-terminal-blue bg-terminal-blue/10",
                        c.badge.tone === "amber" && "border-terminal-amber/40 text-terminal-amber bg-terminal-amber/10",
                        c.badge.tone === "dim" && "border-terminal-line text-terminal-dim")}>{c.badge.text}</span>
                    )}
                  </div>
                  <ul className="mt-2.5 space-y-1">
                    {c.bullets.map((b) => (
                      <li key={b} className="text-[12px] text-terminal-text/80 flex gap-1.5">
                        <span className={active ? "text-terminal-accent" : "text-terminal-dim"}>•</span>{b}
                      </li>
                    ))}
                  </ul>
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-3 pt-1">
            <button onClick={() => setStep("details")}
              className="px-5 py-3 rounded-lg solid-accent font-bold text-[14px] hover:brightness-110">
              Continue
            </button>
            <span className="text-[12px] text-terminal-dim">You can change this later without losing anything.</span>
          </div>
        </section>
      )}

      {step === "details" && (
        <section className="panel p-5 space-y-4">
          <header>
            <h1 className="text-xl font-semibold tracking-tight">
              {choice.needsKeys ? "Paste your access details" : "Nothing to fill in"}
            </h1>
            <p className="text-[13px] text-terminal-dim mt-1 leading-relaxed">
              {choice.needsKeys
                ? "These are stored encrypted on your own server. They never appear in the page again, and they are never sent anywhere except to the exchange you chose."
                : "The practice simulator runs on its own. Press Continue and you are done."}
            </p>
          </header>

          <label className="block">
            <span className="text-[12px] font-semibold">Give it a name (optional)</span>
            <span className="block text-[11px] text-terminal-dim mb-1">So you can tell accounts apart, e.g. “My testnet”.</span>
            <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder={choice.title}
              className="w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60" />
          </label>

          {venue.startsWith("binance") && (
            <div className="space-y-3">
              <Field label="API key" value={apiKey} onChange={setApiKey} placeholder="long string of letters and numbers" />
              <Field label="API secret" value={apiSecret} onChange={setApiSecret} placeholder="the second, longer string" type="password" />
              <div className="flex flex-wrap gap-4 items-center">
                <label className="flex items-center gap-2 text-[13px] cursor-pointer">
                  <input type="checkbox" checked={testnet} onChange={(e) => setTestnet(e.target.checked)} className="w-4 h-4 accent-terminal-accent" />
                  <span>Use Binance <Tip term="Testnet">a practice copy of Binance with fake money</Tip> (recommended)</span>
                </label>
                {venue === "binance_futures" && (
                  <label className="flex items-center gap-2 text-[13px]">
                    <span>Leverage</span>
                    <select value={leverage} onChange={(e) => setLeverage(Number(e.target.value))}
                      className="bg-terminal-bg border border-terminal-line rounded px-2 py-1.5 text-[13px]">
                      {[1, 2, 3, 5].map((l) => <option key={l} value={l}>{l}x{l === 1 ? " (no borrowing)" : ""}</option>)}
                    </select>
                  </label>
                )}
              </div>

              <div className="rounded-lg border border-terminal-line bg-terminal-panel2/40">
                <button onClick={() => setShowHelp((h) => !h)} className="w-full flex items-center justify-between px-3 py-2.5 text-[12px] font-semibold">
                  <span>Where do I get these? (2 minutes, free)</span>
                  <span className="text-terminal-dim">{showHelp ? "−" : "+"}</span>
                </button>
                {showHelp && (
                  <ol className="px-4 pb-3 space-y-1.5 text-[12px] leading-relaxed text-terminal-text/85 list-decimal list-inside">
                    <li>Open Binance and go to <b>Profile → API Management</b>.</li>
                    <li>Press <b>Create API</b>, choose “System generated”, and confirm with your 2FA.</li>
                    <li>Turn on <b>Enable Spot &amp; Margin Trading</b>{venue === "binance_futures" && <> (or <b>Enable Futures</b>)</>}.</li>
                    <li className="text-terminal-amber">Leave <b>withdrawals OFF</b>. The bot never moves money out, and a key that can withdraw is a key that can be stolen.</li>
                    <li>Under <b>Restrict access to trusted IPs</b>, enter your server's IP address.</li>
                    <li>Copy the key and the secret here. The secret is only shown once.</li>
                    {testnet && <li>Using testnet? Get free test coins and separate keys at <b>testnet.binance.vision</b>.</li>}
                    <li>
                      <a href="/binance.html" target="_blank" rel="noopener" className="text-terminal-accent underline">
                        Open the full linking guide
                      </a>{" "}
                      — every permission, every error message, explained.
                    </li>
                  </ol>
                )}
              </div>
              <div className="rounded-lg border border-terminal-line p-3">
                <div className="flex flex-wrap items-center gap-2">
                  <button type="button" onClick={testKeys} disabled={testing || !apiKey.trim() || !apiSecret.trim()}
                    className="px-3 py-1.5 rounded-lg border border-terminal-accent/60 text-terminal-accent text-[12px] font-semibold hover:bg-terminal-accent/10 disabled:opacity-40">
                    {testing ? "Asking Binance…" : "Test these keys now"}
                  </button>
                  <span className="text-[11px] text-terminal-dim">
                    Sends a real request to Binance and saves nothing. Do this before saving the account.
                  </span>
                </div>

                {keyTest && (
                  <div className="mt-2.5 text-[12px] leading-relaxed">
                    <div className={keyTest.ok ? "text-terminal-accent font-semibold" : "text-terminal-red font-semibold"}>
                      {keyTest.ok
                        ? keyTest.public_data_only
                          ? "Connected to Binance — public prices only (no key permissions yet)."
                          : "Keys work: Binance accepted them."
                        : "Binance refused these keys."}
                    </div>
                    {keyTest.ok && !keyTest.public_data_only && (
                      <div className="mt-1 text-terminal-text/85">
                        Balance <b>{keyTest.balance ?? "—"} {keyTest.currency ?? ""}</b>
                        {" · can trade: "}<b>{String(keyTest.checks?.find((c: any) => c.can_trade !== undefined)?.can_trade ?? "unknown")}</b>
                        {" · can withdraw: "}
                        <b className={keyTest.withdrawal_permission ? "text-terminal-red" : "text-terminal-accent"}>
                          {keyTest.withdrawal_permission ? "YES — turn this off" : "no (correct)"}
                        </b>
                      </div>
                    )}
                    {!!keyTest.checks?.length && (
                      <ul className="mt-1 space-y-0.5">
                        {keyTest.checks.map((c: any, i: number) => (
                          <li key={i} className="flex gap-1.5">
                            <span className={c.ok ? "text-terminal-accent" : "text-terminal-red"}>{c.ok ? "✓" : "✕"}</span>
                            <span>{CHECK_LABEL[c.check] ?? c.check}{c.symbols ? ` (${c.symbols} symbols)` : ""}</span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {keyTest.error && (
                      <div className="mt-1 rounded border border-terminal-red/40 bg-terminal-red/5 px-2 py-1.5">
                        <b>{keyTest.error}</b>
                        {keyTest.hint && <div className="mt-0.5">{keyTest.hint}</div>}
                      </div>
                    )}
                    {keyTest.warning && (
                      <div className="mt-1 rounded border border-terminal-amber/50 bg-terminal-amber/5 px-2 py-1.5 text-terminal-amber">
                        {keyTest.warning}: this key can move funds out of your account.
                      </div>
                    )}
                    {keyTest.next_step && <div className="mt-1 text-terminal-dim">{keyTest.next_step}</div>}
                    <a href="/binance.html" target="_blank" rel="noopener" className="mt-1 inline-block text-terminal-accent underline">
                      open the step-by-step linking guide
                    </a>
                  </div>
                )}
              </div>

              <p className="text-[11.5px] text-terminal-dim leading-relaxed">
                No key yet? Leave both boxes empty and continue: you will get <b>real Binance prices with practice money</b>,
                which is a perfectly good way to watch the bot work.
              </p>
            </div>
          )}

          {venue === "mt5" && (
            <div className="space-y-3">
              <div className="rounded-lg border border-terminal-blue/30 bg-terminal-blue/[0.06] px-3 py-2 text-[12px] leading-relaxed">
                <b className="text-terminal-blue">Any MT5 broker works — what matters is the symbol
                names.</b>{" "}
                <a href="/mt5-brokers.html" target="_blank" rel="noopener" className="text-terminal-accent underline">
                  How to check yours in three minutes →
                </a>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Field label="Account number (login)" value={login} onChange={setLogin} placeholder="e.g. 51234567" />
                <Field label="Password" value={password} onChange={setPassword} placeholder="your MT5 password" type="password" />
                <Field label="Server" value={server} onChange={setServer} placeholder="e.g. ICMarkets-Demo" />
                <Field label="MT5 program path" value={terminalPath} onChange={setTerminalPath} placeholder="C:\Program Files\…\terminal64.exe" />
              </div>
              <div className="text-[12px] leading-relaxed text-terminal-amber border border-terminal-amber/30 bg-terminal-amber/5 rounded-lg p-3">
                MetaTrader 5 only works on Windows. If you are not on a Windows machine right now, choose the
                practice simulator instead and come back when the server is ready.
              </div>
            </div>
          )}

          {error && <p className="text-[13px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-lg px-3 py-2">{error}</p>}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button onClick={() => setStep("where")} className="px-4 py-3 rounded-lg border border-terminal-line text-[13px] font-semibold hover:border-terminal-dim">
              Back
            </button>
            <button onClick={save} disabled={busy !== ""}
              className="px-5 py-3 rounded-lg solid-accent font-bold text-[14px] hover:brightness-110 disabled:opacity-50">
              {busy === "save" ? "Saving…" : "Save and check the connection"}
            </button>
            {!choice.needsKeys && (
              <button onClick={onHome} className="text-[12px] text-terminal-dim underline decoration-dotted hover:text-terminal-text">
                skip — keep practising
              </button>
            )}
          </div>
        </section>
      )}

      {step === "check" && (
        <section className="panel p-5 space-y-4">
          <header>
            <h1 className="text-xl font-semibold tracking-tight">Is everything connected?</h1>
            <p className="text-[13px] text-terminal-dim mt-1 leading-relaxed">
              We asked your venue a real question: “can we read this account?”. No orders are placed during this check.
            </p>
          </header>

          {busy === "test" && <Spinner text="Talking to the exchange…" />}

          {report && <ReportCard report={report} venue={venue} />}

          {venue === "mt5" && accountId && (
            <div className="rounded-lg border border-terminal-line p-3">
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" onClick={checkSymbols} disabled={symbolBusy}
                  className="px-3 py-1.5 rounded-lg border border-terminal-accent/60 text-terminal-accent text-[12px] font-semibold hover:bg-terminal-accent/10 disabled:opacity-50">
                  {symbolBusy ? "Asking the terminal…" : "Check my symbol names"}
                </button>
                <span className="text-[11px] text-terminal-dim">
                  Brokers rename instruments (EURUSD.a, GOLD, WS30). This asks your terminal what it
                  actually offers — no orders are placed.
                </span>
              </div>
              {symbols && (
                <div className="mt-2 text-[12px]">
                  {symbols.ok ? (
                    <>
                      <div className="text-terminal-accent font-semibold">
                        {Object.keys(symbols.mapped || {}).length} of{" "}
                        {Object.keys(symbols.mapped || {}).length + (symbols.unmapped?.length || 0)}{" "}
                        instruments found on your account.
                      </div>
                      <ul className="mt-1 space-y-0.5">
                        {Object.entries(symbols.mapped || {}).map(([want, got]) => (
                          <li key={want} className="flex gap-1.5">
                            <span className="text-terminal-accent">✓</span>
                            <span><b>{want}</b> → {String(got)}</span>
                          </li>
                        ))}
                        {(symbols.unmapped || []).map((want: string) => (
                          <li key={want} className="flex gap-1.5">
                            <span className="text-terminal-amber">!</span>
                            <span><b>{want}</b> is not offered by this broker — remove it from the
                              watchlist.</span>
                          </li>
                        ))}
                        {(symbols.ambiguous || []).map((a: any) => (
                          <li key={a.expected} className="flex gap-1.5">
                            <span className="text-terminal-red">✕</span>
                            <span><b>{a.expected}</b> is ambiguous: {a.candidates.join(" / ")} — pick
                              one deliberately rather than letting the app guess.</span>
                          </li>
                        ))}
                      </ul>
                    </>
                  ) : (
                    <div className="rounded border border-terminal-amber/50 bg-terminal-amber/5 px-2 py-1.5 leading-relaxed">
                      {symbols.detail}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {report && !report.ok && (
            <div className="text-[12.5px] leading-relaxed text-terminal-text/85 border border-terminal-line rounded-lg p-3 space-y-1.5">
              <p><b>What you can do:</b></p>
              <ul className="list-disc list-inside space-y-1 text-terminal-dim">
                <li>Read the hint above — it is usually the exact fix.</li>
                <li>Fix it and press <b>Check again</b>.</li>
                <li>Or continue anyway and stay in practice mode; nothing is lost.</li>
              </ul>
            </div>
          )}

          {error && <p className="text-[13px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-lg px-3 py-2">{error}</p>}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button onClick={() => setStep("details")} className="px-4 py-3 rounded-lg border border-terminal-line text-[13px] font-semibold hover:border-terminal-dim">
              Back
            </button>
            {accountId && (
              <button onClick={() => runTest(accountId)} disabled={busy !== ""}
                className="px-4 py-3 rounded-lg border border-terminal-accent/50 text-terminal-accent text-[13px] font-bold hover:bg-terminal-accent/10 disabled:opacity-50">
                {busy === "test" ? "Checking…" : "Check again"}
              </button>
            )}
            <button onClick={() => setStep("start")}
              className="px-5 py-3 rounded-lg solid-accent font-bold text-[14px] hover:brightness-110">
              {report?.ok ? "Looks good — continue" : "Continue anyway"}
            </button>
          </div>
        </section>
      )}

      {step === "start" && (
        <section className="panel p-5 space-y-4">
          <header>
            <h1 className="text-xl font-semibold tracking-tight">
              {done ? "You're running" : "Ready when you are"}
            </h1>
            <p className="text-[13px] text-terminal-dim mt-1 leading-relaxed">
              {done
                ? "The bot is now watching the markets on your account. You can close this page — it keeps running on the server."
                : "One last look before you switch it on."}
            </p>
          </header>

          {!done ? (
            <>
              <dl className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[13px]">
                <Row k="Venue" v={choice.title} />
                <Row k="Environment" v={venue.startsWith("binance") ? (testnet ? "Testnet (fake money)" : "Live (real money)") : venue === "mt5" ? "Your MT5 account" : "Simulator"} />
                <Row k="Trading mode" v={snap?.mode === "live" ? "LIVE — real money" : "Paper — practice money"} />
                <Row k="Risk per trade" v={`${(snap?.risk?.risk_per_trade_pct ?? 0.25).toFixed(2)}% ≈ ${money((snap?.account?.equity ?? 0) * (snap?.risk?.risk_per_trade_pct ?? 0.25) / 100)}`} />
                <Row k="Daily stop" v={`−${(snap?.risk?.max_daily_loss_pct ?? 1).toFixed(2)}% (stops trading for the day)`} />
                <Row k="Markets watched" v={`${(venue.startsWith("binance") ? "Crypto pairs" : venue === "mt5" ? "Your MT5 symbols" : "Built-in markets")}`} />
              </dl>

              <div className="rounded-lg border border-terminal-line bg-terminal-panel2/40 p-3 text-[12.5px] leading-relaxed text-terminal-text/85">
                <b>What happens after you press start:</b> the bot scans for setups, and when one passes every check it
                opens a trade with a {venue === "binance_spot" ? "Binance OCO — a target and a stop-loss sent together" : "stop-loss and a target"} attached.
                If nothing looks good, it does nothing. That is normal.
              </div>

              {error && <p className="text-[13px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-lg px-3 py-2">{error}</p>}

              <div className="flex flex-wrap items-center gap-3 pt-1">
                <button onClick={() => setStep("check")} className="px-4 py-3 rounded-lg border border-terminal-line text-[13px] font-semibold hover:border-terminal-dim">
                  Back
                </button>
                <button onClick={start} disabled={busy !== ""}
                  className="px-6 py-3 rounded-lg solid-accent font-bold text-[15px] hover:brightness-110 disabled:opacity-50">
                  {busy === "start" ? "Starting…" : "Start the bot"}
                </button>
                <button onClick={onHome} className="text-[12px] text-terminal-dim underline decoration-dotted hover:text-terminal-text">
                  leave it off for now
                </button>
              </div>
            </>
          ) : (
            <div className="space-y-3">
              <div className="rounded-xl border border-terminal-accent/40 bg-terminal-accent/10 p-4">
                <div className="text-[15px] font-bold text-terminal-accent">The bot is on.</div>
                <p className="text-[13px] text-terminal-text/85 mt-1 leading-relaxed">
                  It will now look for trades on its own. Check the <b>Home</b> screen any time to see, in plain words,
                  what it is doing and why it skipped anything.
                </p>
              </div>
              <button onClick={onHome} className="px-5 py-3 rounded-lg solid-accent font-bold text-[14px] hover:brightness-110">
                Take me to Home
              </button>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

/* ------------------------------- pieces ------------------------------- */

function Progress({ stepIndex }: { stepIndex: number }) {
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-2 panel px-4 py-3">
      {STEPS.map((s, i) => {
        const state = i < stepIndex ? "done" : i === stepIndex ? "now" : "todo";
        return (
          <li key={s.id} className="flex items-center gap-2">
            <span className={cls("w-6 h-6 rounded-full grid place-items-center text-[11px] font-bold border",
              state === "done" && "solid-accent border-terminal-accent",
              state === "now" && "border-terminal-accent text-terminal-accent",
              state === "todo" && "border-terminal-line text-terminal-dim")}>
              {state === "done" ? "✓" : i + 1}
            </span>
            <span className={cls("text-[12px] font-semibold", state === "todo" ? "text-terminal-dim" : "text-terminal-text")}>{s.label}</span>
            {i < STEPS.length - 1 && <span className="w-6 h-px bg-terminal-line mx-1" />}
          </li>
        );
      })}
    </ol>
  );
}

function Field({ label, value, onChange, placeholder, type = "text" }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string; type?: string;
}) {
  return (
    <label className="block">
      <span className="text-[12px] font-semibold">{label}</span>
      <input type={type} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder}
        autoComplete="off" spellCheck={false}
        className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm font-mono outline-none focus:border-terminal-accent/60" />
    </label>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-terminal-line/50 pb-1.5">
      <dt className="text-terminal-dim">{k}</dt>
      <dd className="text-right font-semibold">{v}</dd>
    </div>
  );
}

function Spinner({ text }: { text: string }) {
  return (
    <div className="flex items-center gap-3 text-[13px] text-terminal-dim py-3">
      <span className="w-4 h-4 rounded-full border-2 border-terminal-line border-t-terminal-accent animate-spin" />
      {text}
    </div>
  );
}

function ReportCard({ report, venue }: { report: any; venue: string }) {
  const ok = !!report.ok;
  const publicOnly = !!report.public_data_only;
  const checks: any[] = report.checks ?? [];

  return (
    <div className={cls("rounded-xl border p-4 space-y-3",
      ok ? "border-terminal-accent/40 bg-terminal-accent/10" : "border-terminal-red/40 bg-terminal-red/10")}>
      <div className="flex items-start gap-3">
        <span className={cls("w-8 h-8 rounded-full grid place-items-center text-[16px] font-bold shrink-0",
          ok ? "solid-accent" : "solid-danger")}>{ok ? "✓" : "!"}</span>
        <div>
          <div className={cls("text-[15px] font-bold", ok ? "text-terminal-accent" : "text-terminal-red")}>
            {ok ? (publicOnly ? "Connected — prices only" : "Connected and working")
                : "We could not connect"}
          </div>
          <p className="text-[12.5px] leading-relaxed text-terminal-text/85 mt-0.5">
            {ok
              ? publicOnly
                ? "We can read real Binance prices. Without keys the bot practises on them — perfect for watching it work."
                : `The bot can see ${report.currency ?? "your"} balances${report.equity !== undefined ? ` (${money(report.equity)})` : ""} and is allowed to trade.`
              : "Nothing was changed and no orders were sent. The message below is from the exchange."}
          </p>
        </div>
      </div>

      {checks.length > 0 && (
        <ul className="space-y-1">
          {checks.map((c, i) => (
            <li key={i} className="flex items-center gap-2 text-[12.5px]">
              <span className={c.ok ? "text-terminal-accent" : "text-terminal-red"}>{c.ok ? "✓" : "✕"}</span>
              <span className="text-terminal-text/85">{CHECK_LABEL[c.check] ?? c.check}</span>
              {c.symbols !== undefined && <span className="text-terminal-dim">({c.symbols} markets)</span>}
            </li>
          ))}
        </ul>
      )}

      {report.withdrawal_permission === true && (
        <p className="text-[12.5px] font-semibold text-terminal-amber border border-terminal-amber/40 bg-terminal-amber/10 rounded-lg p-2.5">
          This key is allowed to withdraw money. Turn that off in Binance before you trade — the bot will never need it.
        </p>
      )}
      {report.withdrawal_permission === false && (
        <p className="text-[12.5px] text-terminal-accent">Withdrawals are disabled on this key. That is exactly right.</p>
      )}

      {report.error && (
        <div className="rounded-lg border border-terminal-line bg-black/40 p-2.5">
          <div className="text-[11px] uppercase tracking-wider text-terminal-dim mb-0.5">The exchange said</div>
          <div className="text-[12px] font-mono break-words text-terminal-text/90">{report.error}</div>
        </div>
      )}
      {report.hint && (
        <p className="text-[12.5px] leading-relaxed text-terminal-amber">→ {report.hint}</p>
      )}
      {venue === "mt5" && report.error?.includes("Windows") && (
        <p className="text-[12px] text-terminal-dim">This is expected on Linux/macOS. MT5 must run on Windows.</p>
      )}
    </div>
  );
}
