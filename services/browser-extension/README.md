# PhishGuard — Browser Extension (Manifest V3)

A minimal, permission-light Chrome/Edge/Firefox extension that:
1. Intercepts every navigation (`webNavigation.onBeforeNavigate`)
2. Calls `POST /v1/check/url` on the API
3. Shows a full-page warning interstitial if the verdict is `phishing` with confidence ≥ 0.6
4. On hover, flags risky links inline (red outline + tooltip)
5. Has a popup showing the cache size + a "check current page" button

## Build / Install

1. Open `chrome://extensions/`
2. Enable "Developer mode"
3. "Load unpacked" → select this directory

## Configure

Edit the `API_BASE` and `API_KEY` in `src/background.ts`, or inject them at build time.

## Privacy

Only minimal permissions: `activeTab`, `storage`, `webNavigation`, `notifications`. No data is sent anywhere except your configured API endpoint.
