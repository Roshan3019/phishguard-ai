// Gmail Add-on (Apps Script)
// On message open → calls /v1/check/email → renders a risk card.

const API_BASE = 'http://localhost:8000';
const API_KEY = 'pdsk_demo-gmail-key';

function onGmailMessageOpen(e) {
  const msg = e.gmail;
  const accessToken = msg.getAccessToken(); // for header enrichment in production
  const subject = msg.getSubject();
  const body = msg.getPlainBody().slice(0, 2000);
  const from = msg.getFrom();

  const resp = UrlFetchApp.fetch(`${API_BASE}/v1/check/email`, {
    method: 'post',
    contentType: 'application/json',
    headers: { 'X-API-Key': API_KEY },
    payload: JSON.stringify({ subject, sender: from, body }),
    muteHttpExceptions: true,
  });
  const v = JSON.parse(resp.getContentText());

  const card = CardService.newCardBuilder()
    .setHeader(CardService.newCardHeader().setTitle('🛡️ PhishGuard').setSubtitle(`Model ${v.model_version}`))
    .addSection(
      CardService.newCardSection()
        .addWidget(
          CardService.newKeyValue()
            .setTopLabel('Verdict')
            .setContent(v.verdict.toUpperCase())
            .setIcon(v.verdict === 'phishing' ? CardService.Icon.WARNING : CardService.Icon.CHECK)
        )
        .addWidget(
          CardService.newKeyValue()
            .setTopLabel('Confidence')
            .setContent(`${Math.round(v.confidence * 100)}%`)
        )
    )
    .addSection(buildReasonsSection(v.reason_codes || []))
    .addSection(
      CardService.newCardSection()
        .addWidget(
          CardService.newTextButton()
            .setText('Report False Positive')
            .setOnClickAction(() => submitFeedback('legitimate', subject, from))
        )
    )
    .build();

  return [card];
}

function buildReasonsSection(reasons) {
  const section = CardService.newCardSection().setHeader('Why');
  reasons.forEach((r) => {
    section.addWidget(
      CardService.newKeyValue()
        .setTopLabel(r.code)
        .setContent(r.description)
    );
  });
  return section;
}

function submitFeedback(label, subject, from) {
  UrlFetchApp.fetch(`${API_BASE}/v1/feedback`, {
    method: 'post',
    contentType: 'application/json',
    headers: { 'X-API-Key': API_KEY },
    payload: JSON.stringify({
      target_type: 'email',
      target_hash: Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, `${subject}|${from}`)
        .map((b) => ('0' + (b & 0xff).toString(16)).slice(-2))
        .join(''),
      corrected_label: label,
      notes: 'Gmail user feedback',
    }),
    muteHttpExceptions: true,
  });
  return CardService.newActionResponseBuilder()
    .setNotification(CardService.newNotification().setText('Feedback recorded — thank you!'))
    .build();
}
