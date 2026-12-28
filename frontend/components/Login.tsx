"use client";
import { useEffect, useState } from "react";
import { api, setToken } from "@/lib/api";

type Mode = { personal: boolean; requires: string; registration: boolean; note: string } | null;

export default function Login({ onAuthed, demo }: { onAuthed: () => void; demo?: { email: string; password: string } }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState(demo?.email ?? "");
  const [password, setPassword] = useState(demo?.password ?? "");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [server, setServer] = useState<Mode>(null);
  const [askPasscode, setAskPasscode] = useState(false);

  // Which kind of installation is this? Personal = one password, no email, no sign-up.
  useEffect(() => {
    let alive = true;
    api.authMode()
      .then((m: any) => { if (alive) setServer(m); })
      .catch(() => { if (alive) setServer({ personal: false, requires: "email+password", registration: true, note: "" }); });
    return () => { alive = false; };
  }, []);

  const personal = server?.personal === true || askPasscode;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setError("");
    try {
      const res = personal
        ? await api.passcode(password)
        : mode === "login" ? await api.login(email, password) : await api.register(email, password, name);
      setToken(res.access_token);
      onAuthed();
    } catch (err: any) {
      setError(friendly(err.message, personal));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen grid place-items-center grid-bg px-4 py-8">
      <div className="w-full max-w-md">
        <div className="flex items-center gap-3 mb-5">
          <div className="w-11 h-11 rounded-xl bg-terminal-accent/15 border border-terminal-accent/40 grid place-items-center">
            <span className="text-terminal-accent font-mono font-bold text-lg">B</span>
          </div>
          <div>
            <h1 className="text-[17px] font-semibold tracking-tight leading-tight">BOMEKI <span className="text-terminal-accent">AI</span></h1>
            <p className="text-[11.5px] text-terminal-dim">Your trading assistant — start with practice money</p>
          </div>
        </div>

        <div className="mb-4 rounded-xl border border-terminal-blue/30 bg-terminal-blue/[0.07] px-3.5 py-3 text-[12.5px] leading-relaxed text-terminal-text/85">
          <b className="text-terminal-blue">Nothing is at risk yet.</b> You start in practice mode: real prices,
          simulated money. Connecting a real account is a separate, deliberate step — and live trading stays locked
          until you type an authorization phrase.
        </div>

        <form onSubmit={submit} className="panel p-5 space-y-3">
          {personal ? (
            <>
              <div className="rounded-lg border border-terminal-line bg-terminal-bg px-3 py-2.5">
                <p className="text-[12px] text-terminal-text/85">
                  <b>Personal installation.</b> This copy is yours alone — one password, no email, no sign-up.
                </p>
              </div>
              <label className="block">
                <span className="text-[12px] font-semibold text-terminal-dim">Password</span>
                <input required autoFocus type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60"
                  placeholder="your password" />
              </label>
            </>
          ) : (
            <>
              <div className="flex gap-1 mb-1">
                {([["login", "I have an account"], ["register", "I am new"]] as const).map(([m, label]) => (
                  <button key={m} type="button" onClick={() => setMode(m)}
                    className={`px-3 py-1.5 rounded-lg text-[12px] font-semibold border ${mode === m ? "border-terminal-accent/60 text-terminal-accent bg-terminal-accent/10" : "border-terminal-line text-terminal-dim hover:text-terminal-text"}`}>
                    {label}
                  </button>
                ))}
              </div>
              {mode === "register" && (
                <label className="block">
                  <span className="text-[12px] font-semibold text-terminal-dim">Your name (optional)</span>
                  <input value={name} onChange={(e) => setName(e.target.value)}
                    className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60" placeholder="Trader" />
                </label>
              )}
              <label className="block">
                <span className="text-[12px] font-semibold text-terminal-dim">Email</span>
                <input required type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60" placeholder="you@example.com" />
              </label>
              <label className="block">
                <span className="text-[12px] font-semibold text-terminal-dim">Password</span>
                <input required type="password" minLength={10} value={password} onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full bg-terminal-bg border border-terminal-line rounded-lg px-3 py-2.5 text-sm outline-none focus:border-terminal-accent/60" placeholder="at least 10 characters" />
              </label>
            </>
          )}

          {error && <p className="text-[12.5px] text-terminal-red border border-terminal-red/30 bg-terminal-red/5 rounded-lg px-3 py-2">{error}</p>}

          <button type="submit" disabled={busy} className="w-full py-3 rounded-lg solid-accent font-bold text-[14px] hover:brightness-110 disabled:opacity-50">
            {busy ? "One moment…" : personal ? "Unlock" : mode === "login" ? "Sign in to the dashboard" : "Create my account"}
          </button>

          {!personal && demo && mode === "login" && (
            <button type="button" onClick={() => { setEmail(demo.email); setPassword(demo.password); }}
              className="w-full py-2 rounded-lg border border-terminal-line text-[12px] text-terminal-dim hover:text-terminal-text hover:border-terminal-dim">
              use the demo account
            </button>
          )}

          {!personal && (
            <button type="button" onClick={() => { setAskPasscode(true); setPassword(""); setError(""); }}
              className="w-full py-2 rounded-lg border border-terminal-line text-[12px] text-terminal-dim hover:text-terminal-text hover:border-terminal-dim">
              this copy has a single password instead
            </button>
          )}

          <p className="text-[11px] leading-relaxed text-terminal-dim">
            Trading involves substantial risk of loss. Past performance is not indicative of future results.
          </p>
        </form>
      </div>
    </div>
  );
}

function friendly(msg: string, personal: boolean) {
  if (/not right|401/i.test(msg)) {
    return personal
      ? "That password is not right. It is the one set in APP_PASSCODE on the server — case sensitive."
      : "That email and password do not match an account. Check the spelling, or create an account.";
  }
  if (/already/i.test(msg)) return "There is already an account with that email — sign in instead.";
  if (/password/i.test(msg) && /short|length|10/i.test(msg)) return "Use a password of at least 10 characters.";
  if (/personal mode is off/i.test(msg)) return "This copy is not in personal mode — use the email and password form.";
  return msg;
}
