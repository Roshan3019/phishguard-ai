"""
FastAPI application entrypoint.

Bootstraps the app, registers routers, configures observability, and
loads ML models on startup.
"""
from __future__ import annotations
import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from .core.config import get_settings
from .core.db import init_db
from .core.logging import configure_logging, new_request_id, request_id_ctx
from .ml.predictor import registry
from .routers import admin, auth, email, feedback, health, url

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("starting up", extra={"version": settings.app_version, "env": settings.environment})
    # load models
    try:
        registry.load()
    except Exception as exc:  # pragma: no cover
        logger.exception("model load failed: %s", exc)
    # init db (best-effort)
    try:
        init_db()
    except Exception as exc:  # logger.warning
        logger.warning("db init failed (degraded mode): %s", exc)
    yield
    logger.info("shutting down")


app = FastAPI(
    title="AI Phishing Detection API",
    description="Real-time URL and email phishing detection with explainable verdicts.",
    version=settings.app_version,
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or new_request_id()
    token = request_id_ctx.set(rid)
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # pragma: no cover
        logger.exception("unhandled error: %s", exc)
        response = JSONResponse(
            status_code=500,
            content={"detail": "internal server error", "request_id": rid},
        )
    elapsed = round((time.perf_counter() - t0) * 1000, 2)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Response-Time-ms"] = str(elapsed)
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "latency_ms": elapsed,
        },
    )
    request_id_ctx.reset(token)
    return response


# Routers
app.include_router(health.router)
app.include_router(url.router, prefix=settings.api_prefix)
app.include_router(email.router, prefix=settings.api_prefix)
app.include_router(feedback.router, prefix=settings.api_prefix)
app.include_router(admin.router, prefix=settings.api_prefix)
app.include_router(auth.router, prefix=settings.api_prefix)

# Prometheus metrics
Instrumentator(
    should_group_status_codes=True,
    excluded_handlers=["/healthz", "/readyz", "/metrics"],
).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)


@app.get("/", include_in_schema=False)
async def root() -> dict:
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "openapi": "/openapi.json",
    }
