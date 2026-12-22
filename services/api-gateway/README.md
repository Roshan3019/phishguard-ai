# Phishing Detection — Inference API

FastAPI service that exposes:
- `POST /v1/check/url` — URL phishing verdict with reason codes
- `POST /v1/check/url/batch` — async batch
- `POST /v1/check/email` — email verdict (headers + body)
- `POST /v1/feedback` — analyst feedback for active learning
- `GET  /v1/admin/*` — models, jobs, api keys, webhooks, analytics
- `GET  /healthz`, `/readyz`, `/metrics`

## Run locally

```bash
pip install -r requirements.txt
python scripts/seed_data.py
python scripts/train_url_model.py
python scripts/seed_emails.py
python scripts/train_email_model.py
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## Test

```bash
pytest -v
```

## Demo

```bash
# get a token
curl -X POST http://localhost:8000/v1/auth/token \
  -H 'Content-Type: application/json' \
  -d '{"username":"demo@phish.dev"}'
```
