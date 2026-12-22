"""
Health/readiness probes for Kubernetes.
"""
from __future__ import annotations
import logging
import time

from fastapi import APIRouter, Response, status

from ..core.config import get_settings
from ..ml.predictor import registry
from ..schemas.models import HealthResponse

router = APIRouter(tags=["health"])
logger = logging.getLogger(__name__)
settings = get_settings()

_T0 = time.time()


@router.get("/healthz", response_model=HealthResponse)
async def liveness() -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        components={
            "uptime_s": round(time.time() - _T0, 1),
            "model_url": "loaded" if registry.url_model else "fallback",
            "model_email": "loaded" if registry.email_model else "fallback",
        },
    )


@router.get("/readyz", response_model=HealthResponse)
async def readiness(response: Response) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.app_version,
        components={"ready": True},
    )
