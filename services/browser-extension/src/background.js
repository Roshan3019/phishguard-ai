// background.js — Manifest V3 service worker
// Intercepts navigation + link clicks, asks the API for a verdict,
// shows a warning interstitial if phishing.

const API_BASE = self.PHISHGUARD_API || 'http://localhost:8000';
const API_KEY = self.PHISHGUARD_API_KEY || 'pdsk_demo-extension-key';

const cache = new Map();
const CACHE_TTL_MS = 15 * 60 * 1000;
const allowOnce = new Map();
const ALLOW_TTL_MS = 5 * 60 * 1000;

function isAllowedTemporarily(url) {
  const exp = allowOnce.get(url);
  if (!exp) return false;
  if (exp < Date.now()) {
    allowOnce.delete(url);
    return false;
  }
  return true;
}

async function getVerdict(url) {
  const hit = cache.get(url);
  if (hit && hit.expires > Date.now()) return hit.verdict;
  try {
    const r = await fetch(`${API_BASE}/v1/check/url`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY },
      body: JSON.stringify({ url }),
    });
    if (!r.ok) {
      return { url, verdict: 'legitimate', confidence: 0, reason_codes: [], model_version: 'error-fallback' };
    }
    const v = await r.json();
    cache.set(url, { verdict: v, expires: Date.now() + CACHE_TTL_MS });
    return v;
  } catch (_err) {
    return { url, verdict: 'legitimate', confidence: 0, reason_codes: [], model_version: 'offline-fallback' };
  }
}

function shouldBlock(v) {
  return v.verdict === 'phishing' && v.confidence >= 0.6;
}

function showWarning(tabId, url, verdict) {
  const reason = (verdict.reason_codes && verdict.reason_codes[0]?.description) || 'High phishing risk';
  const params = new URLSearchParams({
    url,
    confidence: String(Math.round(verdict.confidence * 100)),
    reason,
    model: verdict.model_version || 'PhishGuard URL Model v1.0',
  });
  chrome.tabs.update(tabId, { url: chrome.runtime.getURL(`src/warning.html?${params}`) });
}

// Intercept every navigation
chrome.webNavigation.onBeforeNavigate.addListener(async (details) => {
  if (details.frameId !== 0) return;
  if (details.url.startsWith(chrome.runtime.getURL(''))) return;
  if (
    details.url.startsWith('chrome://') ||
    details.url.startsWith('brave://') ||
    details.url.startsWith('about:') ||
    details.url.startsWith('http://localhost') ||
    details.url.startsWith('http://127.0.0.1') ||
    isAllowedTemporarily(details.url)
  ) {
    return;
  }

  const verdict = await getVerdict(details.url);
  if (shouldBlock(verdict)) {
    showWarning(details.tabId, details.url, verdict);
  }
});

// Intercept link clicks / SPA URL updates
chrome.tabs.onUpdated.addListener(async (tabId, changeInfo) => {
  if (!changeInfo.url) return;
  if (
    changeInfo.url.startsWith(chrome.runtime.getURL('')) ||
    changeInfo.url.startsWith('chrome://') ||
    changeInfo.url.startsWith('brave://') ||
    changeInfo.url.startsWith('http://localhost') ||
    changeInfo.url.startsWith('http://127.0.0.1') ||
    isAllowedTemporarily(changeInfo.url)
  ) {
    return;
  }
  const verdict = await getVerdict(changeInfo.url);
  if (shouldBlock(verdict)) {
    showWarning(tabId, changeInfo.url, verdict);
  }
});

// Cache-based check from content script & popup
chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === 'CHECK_URL' && typeof msg.url === 'string') {
    getVerdict(msg.url).then(sendResponse);
    return true; // async response
  }
  if (msg.type === 'ALLOW_ONCE' && typeof msg.url === 'string') {
    allowOnce.set(msg.url, Date.now() + ALLOW_TTL_MS);
    sendResponse({ ok: true });
    return false;
  }
  if (msg.type === 'GET_STATS') {
    sendResponse({ cacheSize: cache.size });
    return false;
  }
  return false;
});
