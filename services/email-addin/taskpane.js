// taskpane.js — Outlook Add-in: scan the current message
const API_BASE = 'http://localhost:8000';
const API_KEY = 'pdsk_demo-outlook-key';

Office.initialize = () => {
  const item = Office.context.mailbox.item;
  if (!item) return;
  scanMessage(item);
};

async function scanMessage(item) {
  try {
    const subject = item.subject || '';
    const sender = (item.from && item.from.emailAddress) || '';
    const body = (item.body && (item.body.getAsync ? await getBody(item) : item.body)) || '';

    const r = await fetch(`${API_BASE}/v1/check/email`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY },
      body: JSON.stringify({ subject, sender, body }),
    });
    const v = await r.json();
    render(v);
  } catch (err) {
    document.getElementById('result').innerHTML =
      `<p style="color:#c62828">Scan failed: ${err.message || err}</p>`;
  }
}

function getBody(item) {
  return new Promise((resolve) => {
    item.body.getAsync(Office.CoercionType.Text, (res) => resolve(res.value || ''));
  });
}

function render(v) {
  const main = document.getElementById('result');
  main.innerHTML = `
    <div class="verdict ${v.verdict}">${v.verdict.toUpperCase()}</div>
    <p class="conf">Confidence: ${Math.round(v.confidence * 100)}% &middot; Model ${v.model_version}</p>
    <h3>Why:</h3>
    ${(v.reason_codes || []).map(r => `
      <div class="reason"><strong>${r.code}</strong>: ${r.description}</div>
    `).join('')}
  `;
  document.getElementById('report').onclick = () => {
    fetch(`${API_BASE}/v1/feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-API-Key': API_KEY },
      body: JSON.stringify({
        target_type: 'email',
        target_hash: btoa(unescape(encodeURIComponent(subject + '|' + sender))),
        corrected_label: 'legitimate',
        notes: 'Outlook user false-positive report',
      }),
    });
    alert('Thanks — feedback recorded.');
  };
}
