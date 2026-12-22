# Runbook — False-Positive Spike

## Symptoms
- Analyst queue backlog > 2× normal
- Override rate on `legitimate` verdicts > 5% over 1h
- User reports in #support channel

## Diagnosis
```bash
# Check live verdict distribution
curl -H "Authorization: Bearer $TOKEN" \
  http://api/v1/admin/analytics/summary | jq .totals

# Inspect recent verdicts, filter by legitimate
curl -H "Authorization: Bearer $TOKEN" \
  "http://api/v1/admin/verdicts/recent?limit=100" | \
  jq '.items[] | select(.verdict=="legitimate") | {url, confidence, model_version}'
```

## Common Causes
1. **Threshold drift** — model is now too aggressive. Lower `MODEL_THRESHOLD_URL` from 0.5 → 0.6 via ConfigMap and re-deploy.
2. **Distribution shift** — new TLD/region of legitimate traffic. Check `top_brands` in analytics.
3. **Bad data** — feed ingested a bunch of false-positives. Inspect `airflow/dags/retrain_url_model_dag.py` last run.

## Mitigation
1. Bump threshold:
   ```bash
   kubectl -n phish-prod patch configmap inference-api-config \
     --type merge -p '{"data":{"MODEL_THRESHOLD_URL":"0.65"}}'
   kubectl -n phish-prod rollout restart deploy/inference-api
   ```
2. Roll back to previous model version if available:
   ```bash
   aws s3 cp s3://phishguard-prod-data/models/url_xgb.joblib.2024-12-01 \
     /tmp/url_xgb.joblib
   kubectl -n phish-prod cp /tmp/url_xgb.joblib \
     inference-api-xxx:/app/data/models/url_xgb.joblib
   kubectl -n phish-prod rollout restart deploy/inference-api
   ```
3. Notify stakeholders: `#ml-alerts` channel.

## Postmortem
- Add the new TLD / region to the test set
- Retrain: trigger `retrain_url_model` DAG manually
- File a follow-up issue
