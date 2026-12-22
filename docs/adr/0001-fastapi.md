# ADR 0001 — Use FastAPI for the inference layer

## Status
Accepted

## Context
We need a high-throughput, low-latency HTTP API for a security-critical detection service. Options considered:
- Flask
- Django REST Framework
- FastAPI + Uvicorn

## Decision
Use FastAPI 0.115+ on Uvicorn with Gunicorn worker manager.

## Consequences
**Pros**
- Async I/O (great for cache + DB lookups in the hot path)
- Pydantic v2 schemas (compile-time type checking + auto OpenAPI)
- Native OpenAPI / Swagger UI
- Excellent observability (Prometheus middleware available)

**Cons**
- Smaller ecosystem than Django for admin UI (we solved this with a separate React dashboard)
- Async + sync DB drivers can mix poorly (mitigated with SQLAlchemy 2.0 sync session for hot path)
