// warning.js — external script for warning.html (Manifest V3 CSP forbids inline scripts)
(function () {
  const p = new URLSearchParams(location.search);
  const targetUrl = p.get('url') || '';
  const reason = p.get('reason') || 'High phishing risk';
  const confidence = p.get('confidence') || '0';
  const model = p.get('model') || 'PhishGuard URL Model v1.0';

  document.getElementById('url').textContent = targetUrl || '(unknown URL)';
  document.getElementById('reason').textContent = reason;
  document.getElementById('conf').textContent = confidence;
  document.getElementById('model').textContent = model;

  document.getElementById('back').addEventListener('click', () => {
    if (window.history.length > 1) {
      window.history.back();
    } else {
      location.href = 'about:blank';
    }
  });

  document.getElementById('proceed').addEventListener('click', async () => {
    if (!targetUrl) {
      location.href = 'about:blank';
      return;
    }
    try {
      await chrome.runtime.sendMessage({ type: 'ALLOW_ONCE', url: targetUrl });
    } catch (_err) {
      // Ignore if messaging fails
    }
    location.href = targetUrl;
  });
})();
