// content.ts — runs on every page; previews link risk on hover and flags risky links.

(function () {
  const style = document.createElement('style');
  style.textContent = `
    .phishguard-flag {
      background: rgba(255, 0, 0, 0.12) !important;
      outline: 2px solid #d32f2f !important;
      border-radius: 2px !important;
    }
    .phishguard-badge {
      position: absolute;
      z-index: 2147483647;
      background: #d32f2f;
      color: white;
      padding: 6px 10px;
      border-radius: 4px;
      font: 12px/1.2 system-ui, sans-serif;
      box-shadow: 0 2px 8px rgba(0,0,0,0.3);
      max-width: 280px;
    }
  `;
  document.documentElement.appendChild(style);

  const flag = (a: HTMLAnchorElement, reason: string) => {
    a.classList.add('phishguard-flag');
    a.title = `⚠️ PhishGuard: ${reason}`;
  };

  let hoverTimer: number | null = null;
  let badge: HTMLElement | null = null;

  document.addEventListener('mouseover', (e) => {
    const t = e.target as HTMLElement;
    if (t.tagName !== 'A') return;
    const a = t as HTMLAnchorElement;
    if (!a.href || a.href.startsWith(location.origin)) return;
    if (hoverTimer) window.clearTimeout(hoverTimer);
    hoverTimer = window.setTimeout(async () => {
      const verdict = await chrome.runtime.sendMessage({ type: 'CHECK_URL', url: a.href });
      if (verdict && (verdict.verdict === 'phishing' || verdict.verdict === 'suspicious')) {
        flag(a, verdict.reason_codes?.[0]?.description || verdict.verdict);
        if (badge) badge.remove();
        badge = document.createElement('div');
        badge.className = 'phishguard-badge';
        badge.textContent = `⚠️ PhishGuard: ${verdict.verdict.toUpperCase()} (${Math.round(verdict.confidence * 100)}%)`;
        const r = a.getBoundingClientRect();
        badge.style.left = `${r.left + window.scrollX}px`;
        badge.style.top = `${r.bottom + window.scrollY + 4}px`;
        document.body.appendChild(badge);
      }
    }, 400);
  });

  document.addEventListener('mouseout', () => {
    if (hoverTimer) window.clearTimeout(hoverTimer);
    if (badge) {
      badge.remove();
      badge = null;
    }
  });
})();
