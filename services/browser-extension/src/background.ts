// background.ts — Manifest V3 service worker
// Intercepts navigation + link clicks, asks the API for a verdict,
// shows a warning interstitial if phishing.

const API_BASE = (self as any).PHISHGUARD_API || 'http://localhost:8000';
const API_KEY = (self as any).PHISHGUARD_API_KEY || 'pdsk_demo-extension-key';

interface Verdict {
  url: string;
  verdict: 'phishing' | 'suspicious' | 'legitimate';
  confidence: number;
  reason_codes: Array<{ code: string; description: string; weight: number }>;
  model_version: string;
}

const cache = new Map<string, { verdict: Verdict; expires: number }>();
const CACHE_TTL_MS = 15 * 60 * 1000;

async function getVerdict(url: string): Promise<Verdict> {
  const hit = cache.get(url);
  if (hit && hit.expires > Date.now()) return hit.verdict;
  const r = await fetch(`${API_BASE}/v1/check/url`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY },
    body: JSON.stringify({ url }),
  });
  if (!r.ok) {
    return { url, verdict: 'legitimate', confidence: 0, reason_codes: [], model_version: 'error-fallback' };
  }
  const v: Verdict = await r.json();
  cache.set(url, { verdict: v, expires: Date.now() + CACHE_TTL_MS });
  return v;
}

function shouldBlock(v: Verdict): boolean {
  return v.verdict === 'phishing' && v.confidence >= 0.6;
}

function showWarning(tabId: number, url: string, verdict: Verdict) {
  const reason = (verdict.reason_codes[0]?.description) || 'High phishing risk';
  const params = new URLSearchParams({
    url,
    confidence: String(Math.round(verdict.confidence * 100)),
    reason,
  });
  chrome.tabs.update(tabId, { url: chrome.runtime.getURL(`src/warning.html?${params}`) });
}

// Intercept every navigation
chrome.webNavigation.onBeforeNavigate.addListener(async (details) => {
  // only top-frame navigations, ignore our own warning page
  if (details.frameId !== 0) return;
  if (details.url.startsWith(chrome.runtime.getURL(''))) return;
  if (details.url.startsWith('chrome://')) return;

  const verdict = await getVerdict(details.url);
  if (shouldBlock(verdict)) {
    showWarning(details.tabId, details.url, verdict);
  }
});

// Intercept link clicks on pages
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo, tab) => {
  if (changeInfo.url) {
    const verdict = await getVerdict(changeInfo.url);
    if (shouldBlock(verdict)) {
      showWarning(tabId, changeInfo.url, verdict);
    }
  }
});

// Cache-based check from content script
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === 'CHECK_URL' && typeof msg.url === 'string') {
    getVerdict(msg.url).then(sendResponse);
    return true; // async response
  }
  if (msg.type === 'GET_STATS') {
    sendResponse({ cacheSize: cache.size });
    return false;
  }
  return false;
});
