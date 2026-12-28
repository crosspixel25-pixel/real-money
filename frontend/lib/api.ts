export type Snapshot = any;

const TOKEN_KEY = "bomeki_token";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_KEY);
}
export function setToken(t: string | null) {
  if (typeof window === "undefined") return;
  if (t) window.localStorage.setItem(TOKEN_KEY, t);
  else window.localStorage.removeItem(TOKEN_KEY);
}

async function request(path: string, init: RequestInit = {}) {
  const token = getToken();
  const res = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
    cache: "no-store",
  });
  const text = await res.text();
  let body: any = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = { detail: text }; }
  if (!res.ok) {
    const message = body?.detail || `HTTP ${res.status}`;
    const err = new Error(typeof message === "string" ? message : JSON.stringify(message));
    (err as any).status = res.status;
    throw err;
  }
  return body;
}

export const api = {
  authMode: () => request("/api/auth/mode"),
  analysis: (symbol: string, timeframe = "1h") =>
    request(`/api/analysis/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`),
  recordSignificance: () => request("/api/analysis/record/significance"),
  mt5Terminal: () => request("/api/mt5/terminal"),
  symbolMap: (id: number, symbols: string[] = []) =>
    request(`/api/accounts/${id}/symbol-map`, { method: "POST", body: JSON.stringify({ symbols }) }),
  checkKeys: (body: any) => request("/api/accounts/check-keys", { method: "POST", body: JSON.stringify(body) }),
  passcode: (password: string) =>
    request("/api/auth/passcode", { method: "POST", body: JSON.stringify({ password }) }),
  login: (email: string, password: string) =>
    request("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, full_name = "") =>
    request("/api/auth/register", { method: "POST", body: JSON.stringify({ email, password, full_name }) }),
  me: () => request("/api/auth/me"),
  dashboard: () => request("/api/dashboard"),
  health: () => request("/health"),
  start: (body: any) => request("/api/engine/start", { method: "POST", body: JSON.stringify(body) }),
  stop: () => request("/api/engine/stop", { method: "POST" }),
  cycle: () => request("/api/engine/cycle", { method: "POST" }),
  emergencyStop: () => request("/api/engine/emergency-stop", { method: "POST" }),
  closeAll: () => request("/api/engine/close-all", { method: "POST" }),
  news: () => request("/api/news"),
  // CSV comes back as a file, so it is fetched with the token and saved as a blob
  exportTrades: async () => {
    const token = getToken();
    const res = await fetch("/api/trade/export.csv", {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      cache: "no-store",
    });
    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try { detail = (await res.json())?.detail ?? detail; } catch {}
      throw new Error(detail);
    }
    const blob = await res.blob();
    const name = `bomeki-trades-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.csv`;
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(url);
    return name;
  },
  suspend: () => request("/api/engine/suspend", { method: "POST" }),
  resume: () => request("/api/engine/resume", { method: "POST" }),
  livePhrase: () => request("/api/engine/live-phrase"),
  authorizeLive: (phrase: string) =>
    request("/api/engine/authorize-live", { method: "POST", body: JSON.stringify({ phrase }) }),
  logs: () => request("/api/logs"),
  feasibility: () => request("/api/feasibility"),
  updateRisk: (body: any) => request("/api/settings/risk", { method: "PUT", body: JSON.stringify(body) }),
  settings: () => request("/api/settings"),
  saveSettings: (values: any, apply = false) =>
    request("/api/settings", { method: "PUT", body: JSON.stringify({ values, apply }) }),
  resetSettings: () => request("/api/settings/reset", { method: "POST" }),
  backtest: (body: any) => request("/api/backtest/run", { method: "POST", body: JSON.stringify(body) }),
  compare: (body: any) => request("/api/backtest/compare", { method: "POST", body: JSON.stringify(body) }),
  walkForward: (body: any) => request("/api/backtest/walk-forward", { method: "POST", body: JSON.stringify(body) }),
  strategies: () => request("/api/backtest/strategies"),
  venues: () => request("/api/accounts/venues"),
  accounts: () => request("/api/accounts"),
  addAccount: (body: any) => request("/api/accounts", { method: "POST", body: JSON.stringify(body) }),
  testAccount: (id: number) => request(`/api/accounts/${id}/test`, { method: "POST" }),
  selectAccount: (id: number, restart = false) =>
    request(`/api/accounts/${id}/select?restart=${restart}`, { method: "POST" }),
  updateAccount: (id: number, body: any) =>
    request(`/api/accounts/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteAccount: (id: number) => request(`/api/accounts/${id}`, { method: "DELETE" }),
  // core strategy (the validated allocator) — read-only except the gated rebalance
  coreAllocation: () => request("/api/strategy/core"),
  coreOrders: (equity?: number) =>
    request(`/api/strategy/core/orders${equity ? `?equity=${equity}` : ""}`),
  coreCurve: (start = "2018-01-01", costBps = 20) =>
    request(`/api/strategy/core/equity-curve?start=${start}&cost_bps=${costBps}`),
  coreRebalance: (dryRun = true) =>
    request("/api/strategy/core/rebalance", { method: "POST", body: JSON.stringify({ dry_run: dryRun }) }),
  strategyEvidence: () => request("/api/strategy/evidence"),
  // search → analyse → propose → confirm (nothing is placed by the search)
  findTrade: () => request("/api/trade/proposal", { method: "POST" }),
  confirmTrade: (id: string) => request("/api/trade/confirm", { method: "POST", body: JSON.stringify({ id }) }),
  cancelTrade: (id: string) => request("/api/trade/cancel", { method: "POST", body: JSON.stringify({ id }) }),
  pendingTrades: () => request("/api/trade/pending"),
  setPaperBalance: (balance: number) =>
    request("/api/trade/paper-balance", { method: "POST", body: JSON.stringify({ balance }) }),
  strategyRegistry: () => request("/api/strategy/registry"),
};
