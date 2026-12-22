// API client for the dashboard
const API_BASE = ''; // proxied via vite

export type VerdictLabel = 'phishing' | 'suspicious' | 'legitimate';

export interface Verdict {
  id: number;
  target_type: 'url' | 'email';
  target_hash: string;
  url: string;
  verdict: VerdictLabel;
  confidence: number;
  model_version: string;
  created_at: string;
  cached?: boolean;
  analyst_status?: 'confirmed' | 'overridden' | null;
  corrected_label?: VerdictLabel | null;
  reason_codes: Array<{ code: string; description: string; weight: number }>;
}

export interface AnalyticsSummary {
  totals: {
    verdicts_24h: number;
    phishing_24h: number;
    suspicious_24h?: number;
    legit_24h?: number;
    total_all_time?: number;
    fpr_7d: number;
    fnr_7d: number;
  };
  series: Array<{ date: string; total: number; phishing: number; suspicious: number; legit: number }>;
  top_brands: Array<{ brand: string; count: number }>;
  model_version: string;
}

export interface ModelInfo {
  name: string;
  version: string;
  stage: string;
  metrics: Record<string, number>;
  created_at: string;
}

export async function getToken(username = 'demo@phish.dev') {
  const r = await fetch(`${API_BASE}/v1/auth/token`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username }),
  });
  return r.json();
}

async function authed(path: string, token: string, init?: RequestInit) {
  const r = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(init?.headers || {}),
    },
  });
  if (!r.ok) throw new Error(`API ${path} -> ${r.status}`);
  return r.json();
}

export const api = {
  summary: (t: string): Promise<AnalyticsSummary> => authed('/v1/admin/analytics/summary', t),
  recent: (t: string, limit = 50): Promise<{ items: Verdict[]; count: number }> =>
    authed(`/v1/admin/verdicts/recent?limit=${limit}`, t),
  models: (t: string): Promise<ModelInfo[]> => authed('/v1/admin/models', t),
  health: () => fetch(`${API_BASE}/healthz`).then((r) => r.json()),
  feedback: (
    t: string,
    payload: {
      target_type: 'url' | 'email';
      target_hash: string;
      corrected_label: VerdictLabel;
      notes?: string;
    },
  ) =>
    authed('/v1/feedback', t, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
};

export async function quickCheckUrl(url: string) {
  const r = await fetch(`${API_BASE}/v1/check/url`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-API-Key': 'pdsk_dashboard' },
    body: JSON.stringify({ url, include_features: false }),
  });
  if (!r.ok) throw new Error(`Check failed: ${r.status}`);
  return r.json();
}

export async function quickCheckEmail(payload: {
  subject: string;
  sender: string;
  reply_to?: string;
  body: string;
}) {
  const r = await fetch(`${API_BASE}/v1/check/email`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-API-Key': 'pdsk_dashboard' },
    body: JSON.stringify(payload),
  });
  if (!r.ok) throw new Error(`Email check failed: ${r.status}`);
  return r.json();
}
