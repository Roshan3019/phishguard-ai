// popup.js
const cacheEl = document.getElementById('cache');
const checkBtn = document.getElementById('check');

chrome.runtime.sendMessage({ type: 'GET_STATS' }, (resp) => {
  if (resp) cacheEl.textContent = String(resp.cacheSize || 0);
});

checkBtn.addEventListener('click', async () => {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.url) return;
  const r = await chrome.runtime.sendMessage({ type: 'CHECK_URL', url: tab.url });
  alert(r ? `Verdict: ${r.verdict} (${Math.round(r.confidence * 100)}%)` : 'No response');
});
