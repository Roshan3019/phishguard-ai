# Architecture

## High-Level

The system is split into independent, horizontally-scalable services that communicate over both synchronous (HTTPS) and asynchronous (Kafka) channels. This decoupling lets the ML inference layer scale independently of ingestion and the dashboard.

```
┌─────────────────────────────────────────────────────────────────────┐
│  CLIENTS                                                            │
│  Chrome/Edge Extension │ Gmail/Outlook Add-in │ Dashboard │ API     │
└────────────┬───────────────┬──────────────────┬──────────────────────┘
             ▼ HTTPS          ▼                  ▼
       ┌────────────────────────────────────────────────┐
       │  FastAPI Inference API  (api-gateway)          │
       │  authn · rate-limit · routing · observability   │
       └────────┬──────────────────────────┬─────────────┘
                ▼                          ▼
   ┌──────────────────────┐   ┌──────────────────────────┐
   │  Redis                │   │  PostgreSQL (+ pgvector)  │
   │  hot verdict cache    │   │  orgs · keys · verdicts   │
   │  + rate limit buckets │   │  feedback · audit         │
   └──────────────────────┘   └──────────────────────────┘
                ▼
   ┌──────────────────────────────────────────────────────┐
   │  Feature Extractors  (lexical, host, content, NLP)    │
   │  Pure functions — IDENTICAL at train + serve time.    │
   └─────────────────────┬────────────────────────────────┘
                         ▼
   ┌──────────────────────────────────────────────────────┐
   │  ML Models                                           │
   │  • URL XGBoost (primary)                             │
   │  • URL Lexical LogReg (fallback)                     │
   │  • Email TF-IDF + LogReg / DistilBERT                │
   │  • pHash brand similarity (pgvector / FAISS)         │
   └──────────────────────────────────────────────────────┘
```

## Data Flow — Real-Time URL Check

1. Client intercepts a link hover/click or page navigation event.
2. Sends URL to API Gateway over HTTPS with `X-API-Key`.
3. API checks Redis for a recent verdict (TTL: 15 min for unknown, 24h for known-good).
4. Cache miss → feature extraction runs synchronously with a 150 ms timeout budget.
5. Feature vector sent to the model server → verdict + confidence + reason codes.
6. Verdict cached in Redis, persisted to Postgres (partitioned monthly by `created_at`).
7. Verdict returned to client; if phishing, extension blocks navigation.

## Security Model

- **API keys** — bcrypt-hashed in DB; raw key shown once on creation.
- **JWT** — short-lived, RS256 in production; HS256 in dev.
- **SSRF protection** — feature-extraction worker runs in an isolated, egress-restricted network; private IP ranges and metadata endpoints blocked.
- **Sandbox** — attachment detonation uses a disposable Firecracker microVM.
- **TLS 1.2+** everywhere; at-rest encryption with KMS.

## NFR Targets

| NFR | Target |
|---|---|
| URL inference latency | p95 < 200 ms, p99 < 500 ms |
| Email inference latency | < 5 s |
| Availability | 99.9% (multi-AZ) |
| Throughput | ≥ 500 rps sustained, burst 2000 rps |
| FPR | < 1% |
| FNR | < 3% |
| Model refresh | Weekly retrain + drift-triggered |

## Failure Modes & Mitigations

| Failure | Mitigation |
|---|---|
| ML model server timeout | Circuit-breaker → fast lexical/rule-based fallback |
| Redis down | In-process LRU cache + degrade to no rate-limit |
| WHOIS lookup slow | 100 ms hard timeout; missing feature → default imputation |
| Train/serve skew | Shared extractor module + Feast (planned) + automated parity tests |
| Feature extractor crash | Try/except + impute default; never crash the request |
| Data feed outage | Airflow SLA alerts; model retrain still works on stale data |
