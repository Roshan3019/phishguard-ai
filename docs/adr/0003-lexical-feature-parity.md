# ADR 0003 — Single shared feature extractor for train + serve

## Status
Accepted

## Context
Train/serve skew is the #1 cause of production ML degradation. The two most common sources:
1. Different code paths computing features in offline training vs. online serving
2. Different libraries (pandas vs. polars) producing subtly different results

## Decision
A single Python module `app/ml/extractors.py` containing pure functions. The training scripts and the API both import the exact same functions. No re-implementations, no plugin layers.

## Consequences
**Pros**
- Eliminates an entire class of production bugs
- Trivial to unit-test: pass a URL in, assert feature vector out
- Easy to extend: add a new feature once, both sides get it

**Cons**
- Couples training scripts to runtime image (we mitigate by copying `app/` into the trainer image too)
- Harder to A/B test alternate feature pipelines (we'd need a feature-version flag in v2)
