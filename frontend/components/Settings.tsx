"use client";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { cls, money } from "@/lib/format";
import { Panel, Badge } from "./Stat";

/* Settings — every major knob, generated from the server's registry.

   The screen is not hand-written per field: `GET /api/settings` returns the schema (label, range, unit,
   default, whether it needs a restart) and this component renders it. That means a control cannot exist
   without a validated value behind it, and the value you see afterwards is what the server read back —
   not what you typed.

   Two buttons that mean different things, on purpose:
     · Save       — persists, takes effect on the next engine start
     · Save & apply — persists AND restarts the engine now, then reports what the engine actually uses
   If the engine is stopped, "apply" says so instead of pretending.                                    */

export default function Settings({ snap, onRefresh }: { snap: any; onRefresh: () => void }) {
  const [schema, setSchema] = useState<any>(null);
  const [draft, setDraft] = useState<Record<string, any>>({});
  const [sources, setSources] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [msg, setMsg] = useState<{ tone: "ok" | "warn" | "bad"; text: string } | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [phrase, setPhrase] = useState("");
  const [expected, setExpected] = useState("");
  const [feas, setFeas] = useState<any>(null);

  const load = useCallback(async () => {
    try {
      const s = await api.settings();
      setSchema(s);
      setDraft(s.values);
      setSources(s.sources);
      setFieldErrors({});
    } catch (e: any) {
      setMsg({ tone: "bad", text: e.message });
    }
  }, []);

  /* The engine restart happens on the server in the background — reconnecting a broker is not instant,
     and a button that froze for half a minute would look broken. So we poll until the server tells us the
     restart finished, failed, or is taking unusually long, and then we say exactly that. */
  const waitForRestart = useCallback(async () => {
    const deadline = Date.now() + 120_000;
    while (Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 1200));
      try {
        const s = await api.settings();
        const job = s.job;
        if (job && job.state !== "running") return job;
      } catch { /* keep trying until the deadline */ }
    }
    return { state: "unknown", message: "the restart is taking longer than two minutes — check the log on the home screen", seconds: 120 };
  }, []);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { api.livePhrase().then((r) => setExpected(r.phrase)).catch(() => {}); }, [snap?.cycle]);
  useEffect(() => { api.feasibility().then(setFeas).catch(() => {}); }, [snap?.cycle]);

  const dirty = useMemo(() => {
    if (!schema) return [];
    return Object.keys(draft).filter((k) => JSON.stringify(draft[k]) !== JSON.stringify(schema.values?.[k]));
  }, [draft, schema]);

  const fieldsByGroup = useMemo(() => {
    const out: Record<string, any[]> = {};
    for (const f of schema?.fields ?? []) (out[f.group] ||= []).push(f);
    return out;
  }, [schema]);

  function set(key: string, value: any) {
    setDraft((d) => ({ ...d, [key]: value }));
    setFieldErrors((e) => ({ ...e, [key]: "" }));
  }

  function localCheck(): boolean {
    const errs: Record<string, string> = {};
    for (const f of schema?.fields ?? []) {
      if (f.kind === "number") {
        const n = Number(draft[f.key]);
        if (Number.isNaN(n)) errs[f.key] = "not a number";
        else if (n < f.min || n > f.max) errs[f.key] = `${f.min} – ${f.max}${f.unit ? " " + f.unit : ""}`;
      }
    }
    setFieldErrors(errs);
    return Object.keys(errs).length === 0;
  }

  async function save(apply: boolean) {
    if (!localCheck()) { setMsg({ tone: "bad", text: "some values are outside their allowed range — nothing was saved" }); return; }
    setBusy(apply ? "apply" : "save"); setMsg(null);
    try {
      const values = Object.fromEntries(dirty.map((k) => [k, draft[k]]));
      if (!dirty.length) {
        setMsg({ tone: "warn", text: "nothing changed — edit a value first" });
        return;
      }
      const r = await api.saveSettings(values, apply);
      setDraft(r.values); setSources(r.sources);
      setMsg({ tone: "ok", text: r.note });
      if (r.applying) {
        setMsg({ tone: "warn", text: `${r.note}…` });
        const job = await waitForRestart();
        setMsg({ tone: job.state === "done" ? "ok" : job.state === "unknown" ? "warn" : "bad",
                 text: `saved — ${job.message}${job.seconds ? ` (${job.seconds}s)` : ""}` });
      }
      onRefresh();
      await load();
    } catch (e: any) {
      let detail = e.message;
      try {
        const parsed = JSON.parse(e.message);
        if (parsed?.detail?.fields) {
          setFieldErrors(parsed.detail.fields);
          detail = Object.entries(parsed.detail.fields).map(([k, v]) => `${k}: ${v}`).join(" · ");
        }
      } catch { /* plain message */ }
      setMsg({ tone: "bad", text: detail });
    } finally { setBusy(""); }
  }

  async function reset() {
    setBusy("reset");
    try {
      const r = await api.resetSettings();
      setDraft(r.values); setSources(r.sources);
      setMsg({ tone: "warn", text: r.note });
      if (r.applying) {
        const job = await waitForRestart();
        setMsg({ tone: job.state === "done" ? "ok" : job.state === "unknown" ? "warn" : "bad",
                 text: `defaults restored — ${job.message}${job.seconds ? ` (${job.seconds}s)` : ""}` });
      }
      await load(); onRefresh();
    } catch (e: any) { setMsg({ tone: "bad", text: e.message }); }
    finally { setBusy(""); }
  }

  async function restart(mode: string) {
    setBusy(mode);
    try {
      await api.stop();
      await api.start({ mode, risk: draft });
      setMsg({ tone: "ok", text: `engine restarted in ${mode} mode with the saved values` });
      onRefresh();
    } catch (e: any) { setMsg({ tone: "bad", text: e.message }); }
    finally { setBusy(""); }
  }

  const live = snap?.mode === "live";
  const running = schema?.engine_running;

  return (
    <div className="space-y-3">
      {/* ── the bar that tells you where you stand ── */}
      <section className="card card-pad">
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <h2 className="text-[15px] font-semibold tracking-tight">All settings</h2>
            <p className="text-[12.5px] text-terminal-dim mt-0.5">
              {schema
                ? `${schema.fields.length} settings in ${schema.groups.length} groups · engine ${running ? "running" : "stopped"} · mode ${schema.mode ?? snap?.mode ?? "—"}`
                : "loading…"}
            </p>
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {dirty.length > 0 && <Badge tone="amber">{dirty.length} unsaved</Badge>}
            <button onClick={() => void reset()} disabled={busy !== ""} className="btn btn-ghost">
              {busy === "reset" ? "resetting… waiting for the engine" : "reset to defaults"}
            </button>
            <button onClick={() => void save(false)} disabled={busy !== "" || !dirty.length}
              className="btn btn-ghost disabled:opacity-40">
              {busy === "save" ? "saving…" : "Save"}
            </button>
            <button onClick={() => void save(true)} disabled={busy !== "" || !dirty.length}
              className="px-3.5 py-2 solid-accent text-[12.5px] disabled:opacity-40">
              {busy === "apply" ? "applying… waiting for the engine" : "Save & apply now"}
            </button>
          </div>
        </div>

        {msg && (
          <p className={cls("mt-3 rounded-[10px] border px-3 py-2 text-[12.5px] leading-relaxed",
            msg.tone === "ok" ? "border-terminal-accent/30 bg-terminal-accent/[0.05] text-terminal-accent"
              : msg.tone === "warn" ? "border-terminal-amber/30 bg-terminal-amber/[0.05] text-terminal-amber"
                : "border-terminal-red/30 bg-terminal-red/[0.05] text-terminal-red")}>
            {msg.text}
          </p>
        )}

        <p className="mt-2 text-[11.5px] text-terminal-dim leading-relaxed">
          <b className="text-terminal-text/80">Save</b> stores the value; it takes effect the next time the engine starts.{" "}
          <b className="text-terminal-text/80">Save &amp; apply now</b> also restarts the engine and then shows you what it is
          actually running. Nothing here places an order.
        </p>
      </section>

      {/* ── generated groups ── */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-3">
        {(schema?.groups ?? []).map((g: any) => {
          const fields = fieldsByGroup[g.id] ?? [];
          const changedHere = fields.filter((f) => dirty.includes(f.key)).length;
          return (
            <Panel key={g.id} title={g.title}
              right={<Badge tone={changedHere ? "amber" : g.apply === "live" ? "pos" : "dim"}>
                {changedHere ? `${changedHere} changed` : g.apply === "live" ? "applies live" : "needs restart"}
              </Badge>}>
              <div className="p-4 space-y-3.5">
                <p className="text-[11.5px] text-terminal-dim leading-relaxed">{g.blurb}</p>
                {fields.map((f: any) => (
                  <Field key={f.key} field={f} value={draft[f.key]} source={sources[f.key]}
                    error={fieldErrors[f.key]} onChange={(v) => set(f.key, v)}
                    dirty={dirty.includes(f.key)} />
                ))}
              </div>
            </Panel>
          );
        })}

        {/* ── mode + live authorisation (kept from before, same guarantees) ── */}
        <Panel title="Trading mode" right={<Badge tone={live ? "neg" : "blue"}>{snap?.mode ?? "—"}</Badge>}>
          <div className="p-4 space-y-3">
            <p className="text-[11.5px] text-terminal-dim leading-relaxed">
              Paper mode simulates fills with spread, slippage and commission against live prices. Live mode sends
              real orders and stays locked until you type the authorisation phrase.
            </p>
            <div className="flex flex-wrap gap-1.5">
              <button onClick={() => void restart("paper")} disabled={busy !== ""} className="btn btn-accent">start in paper</button>
              <button onClick={() => void restart("live")} disabled={busy !== ""} className="btn btn-danger">start in live</button>
              <button onClick={() => api.stop().then(onRefresh)} className="btn btn-ghost">stop engine</button>
            </div>
            <div className="border-t border-terminal-line pt-3">
              <div className="kpi-label mb-1">Live authorisation phrase</div>
              {expected ? (
                <>
                  <code className="block text-[11px] font-mono text-terminal-amber bg-terminal-panel2/60 border border-terminal-line rounded-[8px] p-2 mb-2">{expected}</code>
                  <div className="flex gap-1.5">
                    <input value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder="type the phrase exactly"
                      className="flex-1 bg-terminal-panel2/70 border border-terminal-line rounded-[8px] px-2 py-1.5 text-[11.5px] font-mono outline-none focus:border-terminal-red/60" />
                    <button onClick={() => api.authorizeLive(phrase).then(() => { setMsg({ tone: "ok", text: "live trading authorised for this process only — it resets on restart" }); onRefresh(); })
                      .catch((e) => setMsg({ tone: "bad", text: e.message }))} className="btn btn-danger">authorise</button>
                  </div>
                </>
              ) : <p className="text-[11.5px] text-terminal-dim">Start the engine to load the phrase.</p>}
            </div>
          </div>
        </Panel>
      </div>

      {/* ── feasibility: the reality check that stops a $95 account buying gold ── */}
      <Panel title="Position-size feasibility" right={<Badge tone="amber">can your account size even be traded?</Badge>}>
        <div className="p-4">
          <p className="text-[11.5px] text-terminal-dim mb-2 leading-relaxed">
            The engine refuses any trade whose broker minimum volume would exceed the risk budget. Budget at
            current equity: <span className="num text-terminal-text">{feas ? money(feas.risk_budget, 4) : "—"}</span>
          </p>
          <table className="w-full">
            <thead><tr>{["Instrument", "SL distance", "Risk / lot", "Min lot", "Min-lot risk", "Fits budget?"].map((h) =>
              <th key={h} className="th">{h}</th>)}</tr></thead>
            <tbody>
              {(feas?.instruments ?? []).map((r: any) => (
                <tr key={r.symbol} className="row-hover">
                  <td className="td font-medium">{r.symbol}</td>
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
    </div>
  );
}

/* ───────────────────────── field renderer ───────────────────────── */

function Field({ field, value, source, error, onChange, dirty }: {
  field: any; value: any; source?: string; error?: string; onChange: (v: any) => void; dirty: boolean;
}) {
  const { key, label, kind, help, min, max, step, unit, options } = field;
  return (
    <div className={cls("rounded-[10px] border px-3 py-2.5",
      error ? "border-terminal-red/40 bg-terminal-red/[0.04]"
        : dirty ? "border-terminal-amber/40 bg-terminal-amber/[0.04]" : "border-terminal-line")}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <span className="text-[12.5px] font-medium">{label}</span>
            {source && source !== "saved" && (
              <span className="text-[10px] text-terminal-dim">({source === "engine" ? "in use now" : source === "database" ? "saved earlier" : "default"})</span>
            )}
          </div>
          {help && <p className="text-[11px] text-terminal-dim leading-relaxed mt-0.5">{help}</p>}

          {kind === "multi" && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {(options ?? []).map((o: any) => {
                const on = Array.isArray(value) && value.includes(o.value);
                return (
                  <button key={o.value} type="button"
                    onClick={() => onChange(on ? value.filter((x: string) => x !== o.value) : [...(value ?? []), o.value])}
                    className={cls("px-2 py-1 rounded-[7px] border text-[11.5px] transition-colors",
                      on ? "border-terminal-accent/50 text-terminal-accent bg-terminal-accent/10"
                         : "border-terminal-line text-terminal-dim hover:text-terminal-text")}>
                    {o.label}
                  </button>
                );
              })}
              {Array.isArray(value) && value.length === 0 && (
                <span className="text-[11px] text-terminal-amber">nothing selected — the engine will refuse to trade</span>
              )}
            </div>
          )}
        </div>

        {kind === "number" && (
          <div className="shrink-0 text-right">
            <input type="number" value={value ?? ""} min={min} max={max} step={step}
              onChange={(e) => onChange(e.target.value === "" ? "" : Number(e.target.value))}
              className={cls("w-24 bg-terminal-panel2/70 border rounded-[8px] px-2 py-1.5 text-[12.5px] num text-right outline-none focus:border-terminal-text/40",
                error ? "border-terminal-red/60" : "border-terminal-line")} />
            <div className="text-[10px] text-terminal-dim mt-0.5">
              {unit || `${min}–${max}`}
            </div>
          </div>
        )}

        {kind === "bool" && (
          <button type="button" role="switch" aria-checked={!!value} onClick={() => onChange(!value)}
            className={cls("shrink-0 w-9 h-5 rounded-full border relative transition-colors",
              value ? "bg-terminal-accent border-terminal-accent" : "bg-terminal-panel2 border-terminal-line")}>
            <span className={cls("absolute top-0.5 w-3.5 h-3.5 rounded-full transition-all",
              value ? "left-[18px] bg-[rgb(var(--t-on-accent))]" : "left-0.5 bg-terminal-dim")} />
          </button>
        )}
      </div>

      {error && <p className="text-[11px] text-terminal-red mt-1">allowed: {error}</p>}
    </div>
  );
}
