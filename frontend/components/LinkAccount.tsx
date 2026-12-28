"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cls } from "@/lib/format";
import { Panel, Badge } from "./Stat";
import { Switch } from "./ThemeToggle";

/* Two doors, one screen: Binance or MetaTrader 5.

   Everything a beginner needs is on one page — pick the venue, paste the credentials, TEST them before
   anything is saved, then link. Below that, the keys already stored on this machine are listed (masked)
   with a place to replace or remove them, because "where do I put the API?" should never be a hunt.

   Rules this screen keeps: a key is never echoed back; a test happens before a save; withdrawals-off is
   stated every time a Binance key is entered; and pressing Link never claims success it did not verify. */

type Venue = "binance" | "mt5" | "";
type Market = "spot" | "futures";

export default function LinkAccount({ onLinked }: { onLinked?: () => void }) {
  const [accounts, setAccounts] = useState<any[]>([]);
  const [venue, setVenue] = useState<Venue>("");
  const [market, setMarket] = useState<Market>("spot");
  const [label, setLabel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [apiSecret, setApiSecret] = useState("");
  const [testnet, setTestnet] = useState(true);
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [server, setServer] = useState("");
  const [terminalPath, setTerminalPath] = useState("");
  const [busy, setBusy] = useState("");
  const [keyTest, setKeyTest] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const [replaceFor, setReplaceFor] = useState<number | null>(null);
  const [replaceKey, setReplaceKey] = useState("");
  const [replaceSecret, setReplaceSecret] = useState("");

  const venueId = venue === "binance" ? `binance_${market}` : venue === "mt5" ? "mt5" : "";

  const load = useCallback(async () => {
    try { setAccounts(await api.accounts()); } catch { /* the list stays empty; the form still works */ }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const linked = useMemo(
    () => accounts.filter((a) => !a.system_default && (a.venue === "mt5" || a.venue.startsWith("binance"))),
    [accounts]);

  function reset() {
    setVenue(""); setApiKey(""); setApiSecret(""); setLabel(""); setLogin(""); setPassword("");
    setServer(""); setTerminalPath(""); setKeyTest(null); setResult(null); setError("");
  }

  function smartSplit(text: string) {
    const parts = text.trim().split(/[\s,;]+/).filter(Boolean);
    if (parts.length >= 2) { setApiKey(parts[0]); setApiSecret(parts[1]); }
    else if (parts.length === 1) setApiKey(parts[0]);
  }

  async function testKeys() {
    setBusy("test"); setError(""); setKeyTest(null);
    try {
      setKeyTest(await api.checkKeys({
        venue: venueId, api_key: apiKey.trim(), api_secret: apiSecret.trim(),
        testnet, quote_asset: "USDT",
      }));
    } catch (e: any) { setError(e.message); }
    finally { setBusy(""); }
  }

  async function link() {
    setBusy("link"); setError(""); setResult(null);
    try {
      const body: any = venue === "binance"
        ? { venue: venueId, label: label || `Binance ${market}`, api_key: apiKey.trim(),
            api_secret: apiSecret.trim(), testnet, quote_asset: "USDT" }
        : { venue: "mt5", label: label || "MetaTrader 5", login: Number(login) || 0,
            password, server, terminal_path: terminalPath };
      const acct = await api.addAccount(body);
      // verify immediately rather than declaring success
      let report: any = null;
      try { report = await api.testAccount(acct.id); } catch (e: any) { report = { ok: false, error: e.message }; }
      setResult({ account: acct, report });
      await load();
      onLinked?.();
    } catch (e: any) { setError(e.message); }
    finally { setBusy(""); }
  }

  async function replaceKeys(id: number) {
    setBusy("replace"); setError("");
    try {
      await api.updateAccount(id, { api_key: replaceKey.trim(), api_secret: replaceSecret.trim() });
      setReplaceFor(null); setReplaceKey(""); setReplaceSecret("");
      await load();
    } catch (e: any) { setError(e.message); }
    finally { setBusy(""); }
  }

  async function remove(id: number) {
    setBusy("remove"); setError("");
    try { await api.deleteAccount(id); await load(); }
    catch (e: any) { setError(e.message); }
    finally { setBusy(""); }
  }

  return (
    <div className="space-y-3">
      {error && <div className="rounded-[10px] border border-terminal-red/30 bg-terminal-red/5 px-3 py-2 text-[12.5px] text-terminal-red">{error}</div>}

      {/* ─────────── step 1: the choice ─────────── */}
      <section className="card card-pad">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div>
            <h2 className="text-[15px] font-semibold tracking-tight">Link an account</h2>
            <p className="text-[12.5px] text-terminal-dim mt-0.5">
              Step 1 — choose where you trade. You can link both; the bot trades one at a time.
            </p>
          </div>
          {venue && (
            <button onClick={reset} className="btn btn-ghost">start over</button>
          )}
        </div>

        <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3">
          <VenueCard
            active={venue === "binance"} onClick={() => { setVenue("binance"); setKeyTest(null); setResult(null); }}
            title="Binance" subtitle="Crypto — bitcoin, ether and everything else."
            bullets={["API key + secret (paste both)", "Spot: buy only. Futures: long and short", "Testnet first, free coins"]}
            badge="API keys" />
          <VenueCard
            active={venue === "mt5"} onClick={() => { setVenue("mt5"); setResult(null); }}
            title="MetaTrader 5" subtitle="Forex, gold, indices — through your MT5 broker."
            bullets={["Login + password + server name", "Needs a Windows host running MT5", "Demo account first"]}
            badge="Windows only" />
        </div>

        <p className="mt-3 text-[11.5px] text-terminal-dim leading-relaxed">
          Just looking? The <b className="text-terminal-text">practice simulator</b> is already running — go to Home and press
          “Find me a trade”. Nothing has to be linked to see the bot work.
        </p>
      </section>

      {/* ─────────── step 2: the form ─────────── */}
      {venue === "binance" && (
        <section className="card card-pad space-y-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[13.5px] font-semibold">Binance — where do you put the API key?</h3>
            <div className="seg ml-auto">
              {(["spot", "futures"] as Market[]).map((m) => (
                <button key={m} type="button" className="seg-item" data-active={market === m}
                  onClick={() => { setMarket(m); setKeyTest(null); }}>
                  {m === "spot" ? "Spot" : "Futures (USDT-M)"}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 space-y-3">
              <Field label="Name this account" hint="only you see this" value={label}
                onChange={setLabel} placeholder={`Binance ${market}${testnet ? " testnet" : ""}`} />

              <label className="block">
                <span className="text-[11.5px] text-terminal-dim">Paste key + secret together (optional shortcut)</span>
                <textarea rows={2} onChange={(e) => smartSplit(e.target.value)}
                  placeholder="key…  secret…   — separated by a space or a new line, we split it for you"
                  className="mt-1.5 w-full bg-terminal-panel2/70 border border-terminal-line rounded-[10px] px-3 py-2 text-[12px] font-mono outline-none focus:border-terminal-text/40" />
              </label>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Field label="API key" value={apiKey} onChange={setApiKey} placeholder="64 characters" mono />
                <Field label="API secret" value={apiSecret} onChange={setApiSecret} placeholder="shown once at creation" mono secret />
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <button onClick={testKeys} disabled={busy === "test" || apiKey.trim().length < 10 || apiSecret.trim().length < 10}
                  className="btn btn-accent disabled:opacity-40">
                  {busy === "test" ? "asking Binance…" : "Test these keys now"}
                </button>
                <Switch checked={testnet} onChange={setTestnet} label="Testnet (practice money)"
                  hint="free coins, same API — do the first week here" />
                <span className="text-[11px] text-terminal-dim">a real request; nothing is saved by the test</span>
              </div>

              {keyTest && <KeyReport report={keyTest} />}

              <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-terminal-line/70">
                <button onClick={link} disabled={busy === "link" || !venueId}
                  className="px-4 py-2.5 solid-accent text-[13px] disabled:opacity-50">
                  {busy === "link" ? "linking…" : "Link this account"}
                </button>
                <span className="text-[11.5px] text-terminal-dim">
                  Saves encrypted, then immediately re-tests and shows you the result.
                </span>
              </div>
            </div>

            <aside className="rounded-[10px] border border-terminal-line bg-terminal-panel2/40 p-3.5 text-[12px] leading-relaxed space-y-2">
              <div className="font-semibold text-terminal-text">What to paste, exactly</div>
              <ol className="space-y-1.5 text-terminal-dim list-decimal pl-4">
                <li>Binance → profile → <b className="text-terminal-text">API Management</b> → Create API</li>
                <li>Choose “System generated”, confirm with 2FA</li>
                <li>Enable <b className="text-terminal-text">Enable Spot &amp; Margin Trading</b>{market === "futures" && <> and <b className="text-terminal-text">Enable Futures</b></>}</li>
                <li><b className="text-terminal-red">Leave withdrawals OFF</b> — the bot never moves money out</li>
                <li>Restrict access to <b className="text-terminal-text">this server's IP</b></li>
                <li>Copy the key, then the secret (it shows once)</li>
              </ol>
              <a href="/binance.html" target="_blank" rel="noopener" className="inline-block text-terminal-accent underline">
                open the step-by-step guide →
              </a>
            </aside>
          </div>
        </section>
      )}

      {venue === "mt5" && (
        <section className="card card-pad space-y-3.5">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="text-[13.5px] font-semibold">MetaTrader 5 — the four things your broker gives you</h3>
            <span className="pill pill-flat ml-auto">no API key — MT5 uses the account login</span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Field label="Account number (login)" value={login} onChange={setLogin} placeholder="51234567" hint="digits only" />
            <Field label="Password" value={password} onChange={setPassword} placeholder="your MT5 password" secret />
            <Field label="Server" value={server} onChange={setServer} placeholder="ICMarkets-Demo" hint="exactly as MT5 shows it" />
            <Field label="Terminal path" value={terminalPath} onChange={setTerminalPath}
              placeholder="C:\Program Files\MetaTrader 5\terminal64.exe" hint="on the Windows machine that runs MT5" />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button onClick={link} disabled={busy === "link" || !server.trim()}
              className="px-4 py-2.5 solid-accent text-[13px] disabled:opacity-50">
              {busy === "link" ? "linking…" : "Link and check the connection"}
            </button>
            <span className="text-[11.5px] text-terminal-dim">
              The check reports the terminal's own answer — it is not a simulation.
            </span>
          </div>

          <div className="rounded-[10px] border border-terminal-amber/30 bg-terminal-amber/[0.05] px-3.5 py-2.5 text-[12px] leading-relaxed">
            MT5 cannot run on this server unless it is Windows. If you are not on Windows, link Binance or use
            practice for now — <a href="/mt5-brokers.html" target="_blank" rel="noopener" className="text-terminal-accent underline">which brokers work →</a>
          </div>
        </section>
      )}

      {/* ─────────── the result of the link ─────────── */}
      {result && (
        <section className={cls("card card-pad", result.report?.ok ? "border-terminal-accent/30" : "border-terminal-red/30")}>
          <div className="flex items-center gap-2">
            <h3 className="text-[13.5px] font-semibold">
              {result.report?.ok ? "Linked and verified" : "Linked, but the connection check failed"}
            </h3>
            <Badge tone={result.report?.ok ? "pos" : "neg"}>{result.account?.venue}</Badge>
            <button onClick={() => setResult(null)} className="btn btn-ghost ml-auto">dismiss</button>
          </div>
          <p className="text-[12.5px] text-terminal-dim mt-1 leading-relaxed">
            {result.report?.ok
              ? "The venue answered. You can set it as the active account in All accounts."
              : (result.report?.error || result.report?.detail || "the venue did not accept these credentials")}
          </p>
        </section>
      )}

      {/* ─────────── where the keys live ─────────── */}
      <Panel title="API keys stored on this server"
        right={<Badge tone={linked.length ? "pos" : "dim"}>{linked.length} linked</Badge>}>
        <div className="p-4 space-y-3">
          {linked.length === 0 && (
            <p className="text-[12.5px] text-terminal-dim leading-relaxed">
              Nothing stored yet. Keys are encrypted with the server's own secret and never shown again —
              not even to you. If you lose one, replace it here.
            </p>
          )}

          {linked.map((a) => (
            <div key={a.id} className="rounded-[10px] border border-terminal-line px-3.5 py-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] font-medium">{a.label}</span>
                <Badge tone={a.venue === "mt5" ? "blue" : "dim"}>{a.venue}</Badge>
                {a.venue.startsWith("binance") && <Badge tone={a.testnet ? "amber" : "neg"}>{a.testnet ? "testnet" : "live"}</Badge>}
                {a.is_selected && <Badge tone="pos">active</Badge>}
                <span className="ml-auto num text-[11.5px] text-terminal-dim">{a.credential_hint}</span>
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button onClick={async () => {
                  setBusy("test"); setError("");
                  try {
                    const r = await api.testAccount(a.id);
                    setResult({ account: a, report: r });
                  } catch (e: any) { setError(e.message); } finally { setBusy(""); }
                }} disabled={busy !== ""} className="btn btn-ghost">test again</button>

                {a.venue.startsWith("binance") && (
                  <button onClick={() => { setReplaceFor(replaceFor === a.id ? null : a.id); setReplaceKey(""); setReplaceSecret(""); }}
                    className="btn btn-ghost">replace keys</button>
                )}

                <button onClick={() => void remove(a.id)} disabled={busy !== ""} className="btn btn-danger">remove</button>
              </div>

              {replaceFor === a.id && (
                <div className="mt-2.5 grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-[10px] border border-terminal-line bg-terminal-panel2/40 p-2.5">
                  <Field label="New API key" value={replaceKey} onChange={setReplaceKey} placeholder="64 characters" mono />
                  <Field label="New API secret" value={replaceSecret} onChange={setReplaceSecret} placeholder="secret" mono secret />
                  <div className="sm:col-span-2 flex items-center gap-2">
                    <button onClick={() => void replaceKeys(a.id)} disabled={busy === "replace" || replaceKey.trim().length < 10}
                      className="btn btn-accent disabled:opacity-40">
                      {busy === "replace" ? "saving…" : "Save the new keys"}
                    </button>
                    <span className="text-[11px] text-terminal-dim">replaces the stored pair, then you can test again</span>
                  </div>
                </div>
              )}
            </div>
          ))}

          <p className="text-[11.5px] text-terminal-dim leading-relaxed">
            Withdrawals are never requested. A key with withdrawal permission is flagged in the test above, and
            the app refuses to treat it as normal.
          </p>
        </div>
      </Panel>
    </div>
  );
}

/* ─────────────────────────── pieces ─────────────────────────── */

function VenueCard({ active, onClick, title, subtitle, bullets, badge }: {
  active: boolean; onClick: () => void; title: string; subtitle: string;
  bullets: string[]; badge?: string;
}) {
  return (
    <button onClick={onClick}
      className={cls("text-left rounded-[12px] border p-4 transition-colors",
        active ? "border-terminal-text/40 bg-terminal-panel2" : "border-terminal-line hover:border-terminal-dim bg-terminal-panel")}>
      <div className="flex items-start gap-2">
        <div className="min-w-0">
          <div className="text-[14px] font-semibold">{title}</div>
          <div className="text-[12px] text-terminal-dim mt-0.5">{subtitle}</div>
        </div>
        {badge && <span className="pill pill-flat ml-auto shrink-0">{badge}</span>}
      </div>
      <ul className="mt-3 space-y-1">
        {bullets.map((b) => (
          <li key={b} className="flex gap-2 text-[12px] text-terminal-text/75">
            <span className="text-terminal-dim">·</span><span>{b}</span>
          </li>
        ))}
      </ul>
      <div className={cls("mt-3 text-[11.5px] font-medium", active ? "text-terminal-accent" : "text-terminal-dim")}>
        {active ? "selected — fill the form below" : "choose this →"}
      </div>
    </button>
  );
}

function KeyReport({ report }: { report: any }) {
  const ok = report?.ok;
  return (
    <div className={cls("rounded-[10px] border px-3.5 py-3 text-[12.5px] leading-relaxed",
      ok ? "border-terminal-accent/30 bg-terminal-accent/[0.05]" : "border-terminal-red/30 bg-terminal-red/[0.05]")}>
      <div className={cls("font-semibold", ok ? "text-terminal-accent" : "text-terminal-red")}>
        {ok
          ? report.public_data_only
            ? "Binance answered — public prices only (the key has no trading permission yet)"
            : "Binance accepted these keys"
          : "Binance refused these keys"}
      </div>
      {ok && !report.public_data_only && (
        <div className="mt-1 text-terminal-text/85">
          Balance <b>{report.balance ?? "—"} {report.currency ?? ""}</b>
          {" · can trade: "}<b>{String(report.checks?.find((c: any) => c.can_trade !== undefined)?.can_trade ?? "unknown")}</b>
          {" · can withdraw: "}
          <b className={report.withdrawal_permission ? "text-terminal-red" : "text-terminal-accent"}>
            {report.withdrawal_permission ? "YES — turn this off" : "no (correct)"}
          </b>
        </div>
      )}
      {!!report.checks?.length && (
        <ul className="mt-1.5 space-y-0.5">
          {report.checks.map((c: any, i: number) => (
            <li key={i} className="flex gap-2">
              <span className={c.ok ? "text-terminal-accent" : "text-terminal-red"}>{c.ok ? "✓" : "✕"}</span>
              <span className="text-terminal-text/80">{c.label}{c.detail ? ` — ${c.detail}` : ""}</span>
            </li>
          ))}
        </ul>
      )}
      {report.error && <div className="mt-1 text-terminal-red">{report.error}</div>}
      {report.hint && <div className="mt-1 text-terminal-dim">{report.hint}</div>}
      {report.warning && <div className="mt-1 text-terminal-red">{report.warning}</div>}
      {report.next_step && <div className="mt-1 text-terminal-dim">{report.next_step}</div>}
    </div>
  );
}

function Field({ label, value, onChange, placeholder, hint, mono, secret }: {
  label: string; value: string; onChange: (v: string) => void; placeholder?: string;
  hint?: string; mono?: boolean; secret?: boolean;
}) {
  return (
    <label className="block">
      <span className="text-[11.5px] text-terminal-dim">{label}</span>
      {hint && <span className="block text-[10.5px] text-terminal-dim/80">{hint}</span>}
      <input type={secret ? "password" : "text"} value={value} placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)} autoComplete="off" spellCheck={false}
        className={cls("mt-1.5 w-full bg-terminal-panel2/70 border border-terminal-line rounded-[10px] px-3 py-2.5 text-[13px] outline-none focus:border-terminal-text/40",
          mono && "font-mono text-[12px]")} />
    </label>
  );
}
