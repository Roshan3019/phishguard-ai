# 🧪 Live Testing Guide

Your API is running at `http://localhost:8000`. Here are every way you can test it.

## ✅ Quick sanity check

```bash
curl -s http://localhost:8000/healthz | python3 -m json.tool
```

You should see:
```json
{ "status": "ok", "version": "1.0.0",
  "components": { "model_url": "loaded", "model_email": "loaded" } }
```

---

## 🔍 1. Score any URL

### Direct curl (any URL)
```bash
curl -s -X POST http://localhost:8000/v1/check/url \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: pdsk_demo' \
  -d '{"url":"https://the-url-you-want-to-test.com"}' | python3 -m json.tool
```

### The make target
```bash
make score URL='https://github.com'
make score URL='http://paypal-secure-login-verify.tk/account'
make score URL='https://google.com'
```

### The interactive script
```bash
./scripts/live_test.sh
# then paste your URL when prompted

# OR pass it as an argument:
./scripts/live_test.sh https://stripe.com
```

### Pretty (jq-free) one-liner
```bash
URL='https://stripe.com'
curl -s -X POST http://localhost:8000/v1/check/url \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: pdsk_demo' \
  -d "{\"url\": \"$URL\"}" | python3 -c "
import json, sys
d = json.load(sys.stdin)
print(f'Verdict:    {d[\"verdict\"]}')
print(f'Confidence: {d[\"confidence\"]*100:.1f}%')
print(f'Latency:    {d[\"latency_ms\"]}ms')
print(f'Cached:     {d[\"cached\"]}')
print('Top reasons:')
for r in d['reason_codes'][:5]:
    print(f'  • {r[\"code\"]:25s} (w={r[\"weight\"]}) {r[\"description\"]}')
"
```

---

## 📧 2. Score any email

```bash
make score-email \
  SUBJECT='URGENT: Verify your account' \
  SENDER='security@paypa1.com' \
  BODY='Click http://paypal-secure.tk/verify immediately to avoid suspension'
```

Or directly:
```bash
curl -s -X POST http://localhost:8000/v1/check/email \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: pdsk_demo' \
  -d '{
    "subject": "URGENT: Account suspended",
    "sender":  "security@paypa1.com",
    "reply_to":"verify@gmail.com",
    "body":    "Click http://paypal-secure.tk/verify immediately"
  }' | python3 -m json.tool
```

---

## 📊 3. Open the dashboard

```bash
open http://localhost:5173
```

You'll see:
- **Overview** — KPIs, 14-day verdict trend, top impersonated brands
- **Analyst Queue** — table of recent verdicts with confirm/override
- **Models** — current model versions + metrics
- **Playground** — interactive URL tester in the browser

---

## 🧪 4. Try these test URLs to see the model in action

| URL | Expected verdict |
|---|---|
| `http://paypal-secure-login-verify.tk/account` | phishing (high) |
| `http://192.168.1.1/login.html` | phishing (IP-as-host) |
| `http://amaz0n-billing.support/verify` | phishing (typosquat + suspicious TLD) |
| `https://www.google.com/search?q=hi` | legitimate |
| `https://github.com/anthropics` | legitimate |
| `https://stripe.com/docs` | legitimate |
| `https://news.ycombinator.com` | legitimate |
| `http://safe-bank.com@paypal-secure.tk/login` | phishing (the @ trick) |

---

## 🛠️ 5. Common workflows

### Re-train after changing the model
```bash
make train           # re-runs seed + train + restarts api-gateway
```

### Tail the logs
```bash
make logs              # api-gateway
make logs-trainer      # trainer
docker compose logs -f # everything
```

### Get a JWT for dashboard calls
```bash
curl -s -X POST http://localhost:8000/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo@phish.dev"}' | python3 -m json.tool
```

### Issue a real API key (for production use)
```bash
TOKEN=$(curl -s -X POST http://localhost:8000/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo"}' | python3 -c "import json,sys;print(json.load(sys.stdin)['access_token'])")

curl -s -X POST http://localhost:8000/v1/admin/api-keys \
  -H "Authorization: Bearer $TOKEN" | python3 -m json.tool
```

### Submit analyst feedback (active learning)
```bash
curl -s -X POST http://localhost:8000/v1/feedback \
  -H 'X-API-Key: pdsk_demo' \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"target_type":"url","target_hash":"sha256-of-url","corrected_label":"phishing","notes":"confirmed by analyst"}' | python3 -m json.tool
```

---

## 🌍 6. Use it from anywhere (browser extension)

1. Open `chrome://extensions/`
2. Enable "Developer mode" (top right)
3. Click "Load unpacked" → select `services/browser-extension/`
4. Open any page, hover a link, see the risk badge
5. Try to navigate to a phishing URL — you'll get a warning interstitial

---

## 📈 7. Watch the metrics (Prometheus)

```bash
curl -s http://localhost:8000/metrics | head -30
```

Includes request rate, latency histograms, status code counts.

---

## 🔁 8. Tear down / restart

```bash
make down        # stop containers, keep data
make up          # restart with same data
make clean       # stop + delete all volumes
make rebuild     # rebuild all images from scratch
```

---

## 🐛 Troubleshooting

**"Connection refused" on port 8000?**
```bash
docker compose ps             # are all containers up?
docker compose logs api-gateway
```

**Models not loaded?**
```bash
docker compose exec api-gateway ls -la /app/data/models/
docker compose exec api-gateway curl -s http://localhost:8000/healthz
```

**Want to re-train?**
```bash
make train
```

**Dashboard says "degraded" or won't load?**
```bash
docker compose logs dashboard
docker compose exec dashboard wget -qO- http://localhost/
```
