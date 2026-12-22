import { useCallback, useEffect, useState } from 'react';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, BarChart, Bar, CartesianGrid, Legend,
} from 'recharts';
import {
  api, getToken, quickCheckEmail, quickCheckUrl,
  AnalyticsSummary, ModelInfo, Verdict, VerdictLabel,
} from './api';

type View = 'overview' | 'queue' | 'models' | 'playground';

export default function App() {
  const [view, setView] = useState<View>('overview');
  const [token, setToken] = useState<string>('');
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [recent, setRecent] = useState<Verdict[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [health, setHealth] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [live, setLive] = useState<boolean>(true);
  const [lastUpdated, setLastUpdated] = useState<string>('');
  const [refreshing, setRefreshing] = useState<boolean>(false);

  const refreshData = useCallback(async (authToken?: string) => {
    const activeToken = authToken || token;
    if (!activeToken) return;
    setRefreshing(true);
    try {
      const [s, r, m, h] = await Promise.all([
        api.summary(activeToken),
        api.recent(activeToken, 50),
        api.models(activeToken),
        api.health().catch(() => null),
      ]);
      setSummary(s);
      setRecent(r.items);
      setModels(m);
      setHealth(h);
      setError(null);
      setLastUpdated(new Date().toLocaleTimeString());
    } catch (e: any) {
      setError(e.message || String(e));
    } finally {
      setRefreshing(false);
    }
  }, [token]);

  useEffect(() => {
    (async () => {
      try {
        const t = await getToken();
        setToken(t.access_token);
        await refreshData(t.access_token);
      } catch (e: any) {
        setError(e.message || String(e));
      }
    })();
  }, []);

  useEffect(() => {
    if (!live || !token) return;
    const id = window.setInterval(() => {
      refreshData(token);
    }, 5000);
    return () => window.clearInterval(id);
  }, [live, token, refreshData]);

  const handleFeedback = async (item: Verdict, label: VerdictLabel) => {
    if (!token) return;
    await api.feedback(token, {
      target_type: item.target_type || 'url',
      target_hash: item.target_hash,
      corrected_label: label,
      notes: `Dashboard analyst action (${label})`,
    });
    await refreshData(token);
  };

  return (
    <div style={{ display: 'grid', gridTemplateColumns: '230px 1fr', minHeight: '100vh' }}>
      <aside style={{ background: '#020617', padding: 24, borderRight: '1px solid #1e293b', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
        <div>
          <h1 style={{ fontSize: 20, margin: '0 0 4px' }}>🛡️ PhishGuard</h1>
          <p style={{ color: '#64748b', fontSize: 12, margin: '0 0 32px' }}>Admin Dashboard v1.0</p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {(['overview', 'queue', 'models', 'playground'] as View[]).map((v) => (
              <div key={v} className={`nav-item ${view === v ? 'active' : ''}`} onClick={() => setView(v)}>
                {v === 'overview' && '📊 Overview'}
                {v === 'queue' && `🚨 Analyst Queue (${recent.length})`}
                {v === 'models' && '🤖 Models'}
                {v === 'playground' && '🧪 Playground'}
              </div>
            ))}
          </div>
        </div>

        <div style={{ marginTop: 32, fontSize: 11, color: '#64748b', display: 'flex', flexDirection: 'column', gap: 8 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer', color: live ? '#86efac' : '#94a3b8' }}>
              <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} />
              <span>{live ? '● Live (5s)' : '○ Paused'}</span>
            </label>
            <button
              onClick={() => refreshData()}
              disabled={refreshing}
              style={{ background: '#1e293b', color: '#e2e8f0', border: '1px solid #334155', padding: '3px 8px', borderRadius: 4, fontSize: 11 }}
            >
              {refreshing ? '…' : 'Refresh'}
            </button>
          </div>
          {lastUpdated && <div>Updated: {lastUpdated}</div>}
          {health && (
            <div style={{ color: '#86efac' }}>
              ● API {health.status} (v{health.version})
            </div>
          )}
          {error && <div style={{ color: '#f87171' }}>⚠ {error}</div>}
        </div>
      </aside>

      <main style={{ padding: 32, overflow: 'auto' }}>
        {view === 'overview' && <Overview summary={summary} onGoPlayground={() => setView('playground')} />}
        {view === 'queue' && <Queue items={recent} onFeedback={handleFeedback} onGoPlayground={() => setView('playground')} />}
        {view === 'models' && <Models models={models} />}
        {view === 'playground' && <Playground onChecked={() => refreshData()} />}
      </main>
    </div>
  );
}

function Overview({ summary, onGoPlayground }: { summary: AnalyticsSummary | null; onGoPlayground: () => void }) {
  if (!summary) return <p>Loading…</p>;
  const hasData = (summary.totals.total_all_time ?? summary.totals.verdicts_24h) > 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h2 style={{ margin: 0 }}>Overview (Live)</h2>
        {!hasData && (
          <button
            onClick={onGoPlayground}
            style={{ background: '#3f51b5', color: 'white', border: 0, padding: '8px 14px', borderRadius: 6 }}
          >
            Test a URL in Playground →
          </button>
        )}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16 }}>
        <Kpi label="Verdicts (24h)" value={summary.totals.verdicts_24h.toLocaleString()} />
        <Kpi label="Phishing caught (24h)" value={summary.totals.phishing_24h.toLocaleString()} accent="#f87171" />
        <Kpi label="FPR (7d)" value={`${(summary.totals.fpr_7d * 100).toFixed(2)}%`} />
        <Kpi label="FNR (7d)" value={`${(summary.totals.fnr_7d * 100).toFixed(2)}%`} />
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Verdicts — 14 day trend</h3>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={summary.series}>
            <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
            <XAxis dataKey="date" stroke="#94a3b8" />
            <YAxis stroke="#94a3b8" allowDecimals={false} />
            <Tooltip contentStyle={{ background: '#1e293b', border: 0 }} />
            <Legend />
            <Line type="monotone" dataKey="phishing" stroke="#f87171" strokeWidth={2} />
            <Line type="monotone" dataKey="suspicious" stroke="#fb923c" />
            <Line type="monotone" dataKey="legit" stroke="#86efac" />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Top impersonated brands (24h)</h3>
        {summary.top_brands.length === 0 ? (
          <p style={{ color: '#94a3b8', margin: 0 }}>
            No brand impersonation hits recorded yet. Check a phishing URL (e.g. PayPal, Microsoft, Amazon) in Playground or via the browser extension.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={summary.top_brands} layout="vertical" margin={{ left: 60 }}>
              <CartesianGrid stroke="#334155" strokeDasharray="3 3" />
              <XAxis type="number" stroke="#94a3b8" allowDecimals={false} />
              <YAxis type="category" dataKey="brand" stroke="#94a3b8" width={140} />
              <Tooltip contentStyle={{ background: '#1e293b', border: 0 }} />
              <Bar dataKey="count" fill="#3f51b5" />
            </BarChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}

function Kpi({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div className="card">
      <div className="kpi-label">{label}</div>
      <div className="kpi" style={{ color: accent }}>{value}</div>
    </div>
  );
}

function Queue({
  items,
  onFeedback,
  onGoPlayground,
}: {
  items: Verdict[];
  onFeedback: (item: Verdict, label: VerdictLabel) => Promise<void>;
  onGoPlayground: () => void;
}) {
  const [busyId, setBusyId] = useState<number | null>(null);

  const act = async (item: Verdict, label: VerdictLabel) => {
    setBusyId(item.id);
    try {
      await onFeedback(item, label);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>Analyst Queue</h2>
        <span style={{ color: '#94a3b8', fontSize: 13 }}>Showing {items.length} most recent live checks</span>
      </div>

      {items.length === 0 ? (
        <div className="card">
          <p style={{ color: '#94a3b8', marginTop: 0 }}>
            No live checks recorded yet. Any URL or email checked via Playground, API, or the browser extension will appear here immediately.
          </p>
          <button
            onClick={onGoPlayground}
            style={{ background: '#3f51b5', color: 'white', border: 0, padding: '8px 14px', borderRadius: 6 }}
          >
            Open Playground →
          </button>
        </div>
      ) : (
        <div className="card" style={{ padding: 0, overflow: 'hidden' }}>
          <table>
            <thead>
              <tr>
                <th>Target</th>
                <th>Verdict</th>
                <th>Confidence</th>
                <th>Model</th>
                <th>When</th>
                <th>Top reason</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {items.map((v) => {
                const flipped: VerdictLabel = v.verdict === 'legitimate' ? 'phishing' : 'legitimate';
                return (
                  <tr key={v.id}>
                    <td className="mono" style={{ maxWidth: 360, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={v.url}>
                      {v.url}
                    </td>
                    <td>
                      <span className={`verdict-pill ${
                        v.verdict === 'phishing' ? 'v-phish' : v.verdict === 'suspicious' ? 'v-susp' : 'v-legit'
                      }`}>{v.verdict}</span>
                    </td>
                    <td>{(v.confidence * 100).toFixed(1)}%</td>
                    <td className="mono" style={{ fontSize: 11, color: '#94a3b8' }}>{v.model_version}</td>
                    <td style={{ color: '#94a3b8' }}>{new Date(v.created_at).toLocaleString()}</td>
                    <td style={{ color: '#cbd5e1' }}>{v.reason_codes?.[0]?.code || '—'}</td>
                    <td>
                      {v.analyst_status ? (
                        <span style={{ fontSize: 12, color: v.analyst_status === 'confirmed' ? '#86efac' : '#fb923c' }}>
                          {v.analyst_status === 'confirmed' ? '✓ Confirmed' : `↺ Overridden → ${v.corrected_label}`}
                        </span>
                      ) : (
                        <>
                          <button
                            disabled={busyId === v.id}
                            onClick={() => act(v, v.verdict)}
                            style={{ background: '#16a34a', color: 'white', border: 0, padding: '4px 10px', borderRadius: 4, marginRight: 4 }}
                          >Confirm</button>
                          <button
                            disabled={busyId === v.id}
                            onClick={() => act(v, flipped)}
                            style={{ background: '#475569', color: 'white', border: 0, padding: '4px 10px', borderRadius: 4 }}
                          >Override → {flipped}</button>
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Models({ models }: { models: ModelInfo[] }) {
  return (
    <div>
      <h2 style={{ margin: '0 0 16px' }}>Model Registry</h2>
      <div style={{ display: 'grid', gap: 16 }}>
        {models.map((m) => (
          <div key={m.name} className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <div>
                <h3 style={{ margin: 0 }}>{m.name}</h3>
                <p className="mono" style={{ color: '#94a3b8', fontSize: 12, margin: '4px 0' }}>{m.version}</p>
              </div>
              <span className="verdict-pill v-legit">{m.stage}</span>
            </div>
            <div style={{ display: 'flex', gap: 24, marginTop: 12, fontSize: 14 }}>
              {Object.entries(m.metrics).map(([k, v]) => (
                <div key={k}>
                  <div className="kpi-label">{k}</div>
                  <div>{typeof v === 'number' ? v.toFixed(4) : v}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function Playground({ onChecked }: { onChecked: () => Promise<void> }) {
  const [mode, setMode] = useState<'url' | 'email'>('url');
  const [url, setUrl] = useState('http://paypal-secure-login-verify.tk/account');
  const [subject, setSubject] = useState('URGENT: Verify your account immediately');
  const [sender, setSender] = useState('security@paypa1.com');
  const [replyTo, setReplyTo] = useState('verify-now@gmail.com');
  const [body, setBody] = useState('Your account will be suspended. Click http://paypal-secure-login.tk');
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  const submitUrl = async (targetUrl?: string) => {
    const u = targetUrl ?? url;
    if (targetUrl) setUrl(targetUrl);
    setLoading(true);
    try {
      const r = await quickCheckUrl(u);
      setResult(r);
      await onChecked();
    } catch (e: any) {
      setResult({ error: e.message });
    }
    setLoading(false);
  };

  const submitEmail = async () => {
    setLoading(true);
    try {
      const r = await quickCheckEmail({ subject, sender, reply_to: replyTo || undefined, body });
      setResult(r);
      await onChecked();
    } catch (e: any) {
      setResult({ error: e.message });
    }
    setLoading(false);
  };

  return (
    <div>
      <h2 style={{ margin: '0 0 16px' }}>Playground</h2>
      <div className="card" style={{ maxWidth: 760 }}>
        <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
          <button
            onClick={() => { setMode('url'); setResult(null); }}
            style={{
              background: mode === 'url' ? '#3f51b5' : '#1e293b',
              color: 'white', border: '1px solid #334155', padding: '6px 14px', borderRadius: 6,
            }}
          >URL Check</button>
          <button
            onClick={() => { setMode('email'); setResult(null); }}
            style={{
              background: mode === 'email' ? '#3f51b5' : '#1e293b',
              color: 'white', border: '1px solid #334155', padding: '6px 14px', borderRadius: 6,
            }}
          >Email Check</button>
        </div>

        {mode === 'url' ? (
          <>
            <label style={{ display: 'block', fontSize: 12, color: '#94a3b8', marginBottom: 4 }}>URL to test</label>
            <div style={{ display: 'flex', gap: 8 }}>
              <input
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && submitUrl()}
                style={{
                  flex: 1, background: '#0f172a', color: '#e2e8f0', border: '1px solid #334155',
                  padding: '10px 12px', borderRadius: 6, fontFamily: 'ui-monospace, monospace', fontSize: 13,
                }}
              />
              <button
                onClick={() => submitUrl()}
                disabled={loading}
                style={{ background: '#3f51b5', color: 'white', border: 0, padding: '0 20px', borderRadius: 6 }}
              >{loading ? '…' : 'Check'}</button>
            </div>
            <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
              {[
                { label: 'Phishing (PayPal .tk)', u: 'http://paypal-secure-login-verify.tk/account' },
                { label: 'Phishing (IP host)', u: 'http://192.168.1.1/login.html' },
                { label: 'Legit (GitHub)', u: 'https://github.com/anthropics' },
                { label: 'Legit (Stripe)', u: 'https://stripe.com/docs' },
              ].map((s) => (
                <button
                  key={s.u}
                  onClick={() => submitUrl(s.u)}
                  style={{ background: '#0f172a', color: '#94a3b8', border: '1px solid #334155', padding: '4px 10px', borderRadius: 4, fontSize: 12 }}
                >{s.label}</button>
              ))}
            </div>
          </>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <input
              placeholder="Subject"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              style={{ background: '#0f172a', color: '#e2e8f0', border: '1px solid #334155', padding: '8px 12px', borderRadius: 6 }}
            />
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <input
                placeholder="Sender"
                value={sender}
                onChange={(e) => setSender(e.target.value)}
                style={{ background: '#0f172a', color: '#e2e8f0', border: '1px solid #334155', padding: '8px 12px', borderRadius: 6 }}
              />
              <input
                placeholder="Reply-To (optional)"
                value={replyTo}
                onChange={(e) => setReplyTo(e.target.value)}
                style={{ background: '#0f172a', color: '#e2e8f0', border: '1px solid #334155', padding: '8px 12px', borderRadius: 6 }}
              />
            </div>
            <textarea
              rows={4}
              placeholder="Email body"
              value={body}
              onChange={(e) => setBody(e.target.value)}
              style={{ background: '#0f172a', color: '#e2e8f0', border: '1px solid #334155', padding: '8px 12px', borderRadius: 6 }}
            />
            <div>
              <button
                onClick={submitEmail}
                disabled={loading}
                style={{ background: '#3f51b5', color: 'white', border: 0, padding: '8px 20px', borderRadius: 6 }}
              >{loading ? '…' : 'Check Email'}</button>
            </div>
          </div>
        )}

        {result && !result.error && (
          <div style={{ marginTop: 20 }}>
            <div style={{
              fontSize: 22, fontWeight: 700, marginBottom: 8,
              color: result.verdict === 'phishing' ? '#f87171' : result.verdict === 'suspicious' ? '#fb923c' : '#86efac',
            }}>
              {result.verdict.toUpperCase()} · {(result.confidence * 100).toFixed(1)}%
            </div>
            <div style={{ color: '#94a3b8', fontSize: 12, marginBottom: 12 }}>
              Model <span className="mono">{result.model_version}</span>
              {result.latency_ms !== undefined && ` · Latency ${result.latency_ms}ms`}
              {result.cached && ' · cached'}
            </div>
            <h4>Reason codes</h4>
            {result.reason_codes.length === 0 ? (
              <div style={{ color: '#94a3b8', fontSize: 13 }}>No suspicious indicators flagged.</div>
            ) : (
              result.reason_codes.map((r: any) => (
                <div key={r.code} style={{ padding: 8, background: '#0f172a', borderRadius: 4, marginBottom: 4 }}>
                  <strong>{r.code}</strong> (w={r.weight}): {r.description}
                </div>
              ))
            )}
          </div>
        )}
        {result?.error && <p style={{ color: '#f87171', marginTop: 12 }}>{result.error}</p>}
      </div>
    </div>
  );
}
