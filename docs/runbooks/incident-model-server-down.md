# Runbook — Model Server Outage

## Symptoms
- PagerDuty: `InferenceLatencyP99 > 1000ms` for 5m
- `/v1/check/url` returning 5xx
- Dashboard shows degraded model status

## Immediate Actions
1. Check pod health:
   ```bash
   kubectl -n phish-prod get pods -l app=inference-api
   kubectl -n phish-prod logs -l app=inference-api --tail=200
   ```
2. Check model artifacts:
   ```bash
   kubectl -n phish-prod exec -it deploy/inference-api -- \
     ls -la /app/data/models/
   ```
3. The `predict_url` path **automatically falls back** to the rule-based scorer if `url_model is None` — verify the response body still has `model_version: "rule-fallback-1.0"`.

## If pods are crash-looping
- Most likely a bad model artifact. Revert to the last good S3 version:
  ```bash
  aws s3 cp s3://phishguard-prod-data/models/url_xgb.joblib.bak \
    /tmp/url_xgb.joblib
  kubectl -n phish-prod cp /tmp/url_xgb.joblib \
    $(kubectl -n phish-prod get pod -l app=inference-api -o name | head -1):/app/data/models/url_xgb.joblib
  kubectl -n phish-prod rollout restart deploy/inference-api
  ```

## If DB is unreachable
- The service degrades gracefully: cache + model inference still work, but verdicts aren't persisted. Verdict log is in JSON logs (Loki). Once DB is back, re-ingest from logs.

## Communication
- Update status page: "PhishGuard API — degraded; core detection still operational on rule-based fallback."
