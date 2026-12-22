# ADR 0002 — XGBoost as the primary URL classifier

## Status
Accepted

## Context
Three viable model families for tabular URL features:
- Logistic Regression (interpretable, fast)
- Gradient Boosted Trees (XGBoost, LightGBM)
- Character-level CNN / small Transformer (deep)

## Decision
XGBoost as the primary model with a LogReg lexical baseline as a fast fallback.

## Consequences
**Pros**
- p95 inference < 1ms on CPU → trivially within the 200ms p95 budget
- Handles missing features gracefully (imputation in extractor)
- SHAP explainability is mature
- Domain-stratified CV showed ≥ 0.99 AUC

**Cons**
- Adversaries can craft evasions specific to the feature set → mitigated by ensemble with raw-string character CNN in v2
- Doesn't directly model the raw URL string → consider adding a char-CNN branch in v1.1
