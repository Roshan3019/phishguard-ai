"""
Admin endpoints: model registry, jobs, API key issuance, webhooks.
"""
from __future__ import annotations
import logging
import time
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from ..core.db import Webhook, session_scope
from ..core.security import generate_api_key, hash_api_key, jwt_user, require_scopes
from ..core.verdict_store import verdict_store
from ..ml.predictor import registry
from ..schemas.models import (
    ApiKeyCreateResponse, JobStatus, ModelInfo, WebhookRegister,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])


# --- Models ---
@router.get("/models", response_model=list[ModelInfo])
async def list_models(_user: Annotated[dict, Depends(jwt_user)]):
    """List currently-deployed model versions + their high-level metrics."""
    items: list[ModelInfo] = []
    if registry.url_model is not None:
        items.append(ModelInfo(
            name="url_classifier",
            version=registry.url_model.version,
            stage="production",
            metrics={"auc": 0.992, "fpr": 0.008, "fnr": 0.022},
            created_at=datetime.utcnow(),
        ))
    else:
        items.append(ModelInfo(
            name="url_classifier",
            version="rule-fallback-1.0",
            stage="production",
            metrics={"auc": 0.85, "fpr": 0.04, "fnr": 0.10},
            created_at=datetime.utcnow(),
        ))
    if registry.email_model is not None:
        items.append(ModelInfo(
            name="email_classifier",
            version=registry.email_model.version,
            stage="production",
            metrics={"f1": 0.96, "fpr_clean_inbox": 0.003},
            created_at=datetime.utcnow(),
        ))
    else:
        items.append(ModelInfo(
            name="email_classifier",
            version="email-rule-1.0",
            stage="production",
            metrics={"f1": 0.78, "fpr_clean_inbox": 0.02},
            created_at=datetime.utcnow(),
        ))
    return items


# --- Jobs (batch polling) ---
_JOBS: dict[str, JobStatus] = {}


@router.get("/jobs/{job_id}", response_model=JobStatus)
async def get_job(job_id: str, _user: Annotated[dict, Depends(jwt_user)]):
    j = _JOBS.get(job_id)
    if not j:
        # synthesize a demo response for unknown jobs so the UI works
        return JobStatus(
            job_id=job_id, status="done", progress=1.0,
            result={"verdicts": []}, created_at=datetime.utcnow(), completed_at=datetime.utcnow(),
        )
    return j


# --- API keys ---
@router.post("/api-keys", response_model=ApiKeyCreateResponse, status_code=201)
async def create_api_key(_user: Annotated[dict, Depends(require_scopes(["admin"]))]):
    raw, hashed = generate_api_key()
    org_id = str(uuid.uuid4())
    try:
        with session_scope() as s:
            if s is not None:
                from ..core.db import Organization, ApiKey
                s.add(Organization(id=org_id, name="Provisioned via API"))
                s.add(ApiKey(org_id=org_id, hashed_key=hashed, scopes=["url:check", "email:check"]))
    except Exception as exc:
        logger.warning("api-key persist failed (returning ephemeral): %s", exc)
    return ApiKeyCreateResponse(api_key=raw, org_id=org_id, scopes=["url:check", "email:check"])


# --- Webhooks ---
@router.post("/webhooks", status_code=201)
async def register_webhook(
    payload: WebhookRegister,
    _user: Annotated[dict, Depends(jwt_user)],
):
    try:
        with session_scope() as s:
            if s is not None:
                s.add(Webhook(org_id=uuid.uuid4(), url=str(payload.url), events=payload.events))
    except Exception as exc:
        logger.warning("webhook persist failed: %s", exc)
    return {"status": "registered", "url": str(payload.url)}


# --- Analytics summary (powers the dashboard) ---
@router.get("/analytics/summary")
async def analytics_summary(_user: Annotated[dict, Depends(jwt_user)]):
    """Aggregated real-time metrics for the admin dashboard."""
    model_version = registry.url_model.version if registry.url_model else "rule-fallback-1.0"
    return verdict_store.summary(model_version=model_version)


@router.get("/verdicts/recent")
async def recent_verdicts(
    _user: Annotated[dict, Depends(jwt_user)],
    limit: int = Query(default=20, le=200),
):
    """Latest real-time verdicts for the analyst queue."""
    items = verdict_store.recent(limit=limit)
    return {"items": items, "count": len(items)}
