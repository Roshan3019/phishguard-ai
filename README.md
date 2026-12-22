# 🛡️ PhishGuard — AI-Powered Phishing Detection System

An end-to-end, real-time phishing detection platform that classifies **URLs** and **emails** as `phishing`, `suspicious`, or `legitimate` with explainable reason codes, a live analyst dashboard, and a Manifest V3 browser extension.

---

## ✨ Features

- **Real-Time URL Classification** — Extracts 28+ lexical and structural features (`extractors.py`) and scores them using an **XGBoost** classifier (`url_xgb.joblib`), with a circuit-breaker heuristic fallback (`_rule_score`) if models are unavailable.
- **Email Phishing Detection** — Combines email header checks (`reply_to` mismatch, SPF/DKIM/DMARC flags, embedded URL risk) with a **TF-IDF + Logistic Regression** NLP pipeline (`email_lr.joblib`).
- **Live Admin Dashboard (`React + Vite + Recharts`)** — Auto-refreshing (5s polling) **Overview**, **Analyst Queue** (with working Confirm / Override active-learning feedback), **Model Registry**, and **URL + Email Playground**.
- **Browser Extension (Chrome / Brave / Edge — Manifest V3)** — Intercepts risky navigations with a warning interstitial, highlights suspicious links on hover, and supports temporary "Proceed anyway" overrides.
- **Email Add-in** — Scaffolds for Gmail (`Code.gs`) and Outlook (`taskpane.html` / `taskpane.js`).
- **Production-Ready Stack** — FastAPI, PostgreSQL, Redis (with in-memory LRU fallback), Prometheus `/metrics`, Docker Compose, Kubernetes (Kustomize), Terraform (AWS), and Airflow MLOps DAGs.

---

## 🏗️ Architecture

```text
┌──────────────────────────────────────────────────────────────────┐
│  CLIENTS                                                         │
│  Browser Extension (MV3) │ Email Add-in │ Live Dashboard (:5173) │
└──────────────────────────┬──────────────┬────────────────────────┘
                           ▼              ▼
             ┌──────────────────────────────────────┐
             │  FastAPI API Gateway (:8000)         │
             │  API Key / JWT Auth · Rate Limiting  │
             │  Prometheus /metrics · /docs         │
             └──────┬──────────────────────┬────────┘
                    ▼                      ▼
        ┌───────────────────┐  ┌─────────────────────────┐
        │  Redis (:6379)    │  │  PostgreSQL (:5432)     │
        │  Verdict Cache    │  │  Verdicts, Feedback,    │
        │  (LRU fallback)   │  │  API Keys & Orgs        │
        └───────────────────┘  └─────────────────────────┘
                    ▼
        ┌──────────────────────────────────────┐
        │  ML Inference & Feature Extraction   │
        │  • URL:   Lexical Features + XGBoost │
        │  • Email: Headers + TF-IDF + LogReg  │
        └──────────────────────────────────────┘
```

---

## 📁 Repository Structure

```text
phishing-detection-system/
├── services/
│   ├── api-gateway/             # FastAPI backend, ML predictors, seed/train scripts, pytest suite
│   ├── dashboard/               # React + TypeScript + Vite + Tailwind + Recharts admin UI
│   ├── browser-extension/       # Manifest V3 Chrome/Brave extension (ready to load unpacked)
│   └── email-addin/             # Gmail Apps Script + Outlook Office JS add-in
├── airflow/dags/                # Weekly retrain & daily drift-check DAGs
├── infra/
│   ├── terraform/               # AWS IaC modules (VPC, EKS, RDS, Redis, MSK, S3, KMS, WAF)
│   └── k8s/                     # Kubernetes base + staging/prod Kustomize overlays
├── docs/
│   ├── architecture.md          # System architecture deep dive
│   ├── adr/                     # Architecture Decision Records
│   └── runbooks/                # Incident response playbooks
├── scripts/live_test.sh         # Interactive CLI URL tester
├── tests/load/url_check.js      # k6 load test script
├── docker-compose.yml           # Local stack (Postgres, Redis, API, Dashboard, Trainer)
├── Makefile                     # Convenience targets (up, train, test, score, clean)
└── API_SPEC.md                  # OpenAPI 3.0 specification
```

---

## 🚀 Step-by-Step Guide to Run the Project

### Option 1: Full Stack with Docker (Recommended)

**Prerequisites:** Docker Desktop (with `docker-compose` or `docker compose`).

1. **Clone & enter the project directory:**
   ```bash
   git clone <your-repo-url>
   cd phishing-detection-system
   ```

2. **Build and start all containers** (`postgres`, `redis`, `api-gateway`, `dashboard`, and `trainer`):
   ```bash
   docker-compose up -d --build
   ```
   *(If your Docker installation uses Compose v2, `make up` or `docker compose up -d --build` also works.)*

   The `trainer` service automatically generates seed datasets and trains both the URL XGBoost model and Email Logistic Regression model into the shared `model-data` volume.

3. **Verify the API and ML models are loaded:**
   ```bash
   curl -s http://localhost:8000/healthz | python3 -m json.tool
   ```
   Expected output:
   ```json
   {
     "status": "ok",
     "version": "1.0.0",
     "components": {
       "model_url": "loaded",
       "model_email": "loaded"
     }
   }
   ```
   *(If models show `"fallback"`, wait a few seconds for `trainer` to finish and run `docker-compose restart api-gateway`.)*

4. **Open the Live Dashboard & API Docs:**
   - **Admin Dashboard:** http://localhost:5173
   - **Interactive Swagger Docs:** http://localhost:8000/docs

5. **Run the automated test suite:**
   ```bash
   docker-compose exec api-gateway pytest -v
   ```

---

### Option 2: Run Locally Without Docker (Python + Node)

The API automatically falls back to an in-process LRU cache and in-memory verdict store when Redis/PostgreSQL are not running, so you can run it directly on your machine:

1. **Start the FastAPI Backend (Terminal 1):**
   ```bash
   cd services/api-gateway
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt

   # Optional: generate seed data & train models locally
   python scripts/seed_data.py
   python scripts/train_url_model.py
   python scripts/seed_emails.py
   python scripts/train_email_model.py

   # Start the API pointing at local model artifacts
   URL_MODEL_PATH=./data/models/url_xgb.joblib \
   URL_VECTORIZER_PATH=./data/models/url_vectorizer.joblib \
   EMAIL_MODEL_PATH=./data/models/email_lr.joblib \
   uvicorn app.main:app --reload --port 8000
   ```

2. **Start the React Dashboard (Terminal 2):**
   ```bash
   cd services/dashboard
   npm install
   npm run dev
   ```
   Open http://localhost:5173.

---

### Option 3: Load the Browser Extension (Chrome / Brave / Edge)

1. Ensure the API Gateway is running on `http://localhost:8000`.
2. Open `chrome://extensions/` (or `brave://extensions/`).
3. Enable **Developer mode** (top right).
4. Click **Load unpacked** and select `services/browser-extension/`.
5. Hover over external links to see risk badges, or visit a suspicious URL to trigger the warning interstitial.

---

## 🧪 Testing & Live Scoring Examples

```bash
# Interactive URL check script
./scripts/live_test.sh http://paypal-secure-login-verify.tk/account

# Check a URL via curl
curl -s -X POST http://localhost:8000/v1/check/url \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: pdsk_demo' \
  -d '{"url":"http://paypal-secure-login-verify.tk/account"}' | python3 -m json.tool

# Check an Email via curl
curl -s -X POST http://localhost:8000/v1/check/email \
  -H 'Content-Type: application/json' \
  -H 'X-API-Key: pdsk_demo' \
  -d '{
    "subject": "URGENT: Verify your account now",
    "sender": "security@paypa1.com",
    "reply_to": "verify-now@gmail.com",
    "body": "Your account will be suspended. Click http://paypal-secure-login.tk"
  }' | python3 -m json.tool
```

---

## 🛠️ Common Management Commands

```bash
docker-compose down                 # Stop containers (keeps DB & trained models)
docker-compose down -v              # Stop containers & delete volumes
docker-compose logs -f api-gateway  # Tail API logs
docker-compose exec trainer python scripts/train_url_model.py  # Retrain URL model
```

---

## 📚 Additional Documentation

- [docs/architecture.md](docs/architecture.md) — Detailed system architecture
- [LIVE_TESTING.md](LIVE_TESTING.md) — Extended live testing & curl cookbook
- [API_SPEC.md](API_SPEC.md) — OpenAPI 3.0 specification
- [docs/runbooks/](docs/runbooks/) — Incident response playbooks

## 📜 License

MIT — built by Roshan Patel
