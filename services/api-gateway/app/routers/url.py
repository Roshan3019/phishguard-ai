"""
URL checking endpoints — the hot path of the system.
"""
from __future__ import annotations
import hashlib
import logging
import time
import uuid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core.cache import cache
from ..core.config import get_settings
from ..core.db import Verdict, session_scope
from ..core.rate_limit import enforce_rate_limit
from ..core.security import api_key_auth
from ..core.verdict_store import verdict_store
from ..ml.predictor import hash_target, registry
from ..schemas.models import (
    UrlBatchRequest, UrlBatchResponse, UrlCheckRequest, UrlCheckResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/check/url", tags=["url"])
settings = get_settings()


@router.post("", response_model=UrlCheckResponse)
async def check_url(
    payload: UrlCheckRequest,
    request: Request,
    org_id: Annotated[str, Depends(api_key_auth)],
    _rl: Annotated[None, Depends(enforce_rate_limit)],
) -> UrlCheckResponse:
    t0 = time.perf_counter()
    target_hash = hash_target(payload.url)
    cache_key = f"url:{target_hash}"

    cached = await cache.get(cache_key)
    if cached:
        cached["cached"] = True
        cached["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        verdict_store.record(
            target_type="url",
            target_hash=target_hash,
            display_target=payload.url,
            verdict=cached["verdict"],
            confidence=cached["confidence"],
            model_version=cached["model_version"],
            reason_codes=cached.get("reason_codes", []),
            cached=True,
        )
        return UrlCheckResponse(**cached)

    result = registry.predict_url(payload.url)
    elapsed = round((time.perf_counter() - t0) * 1000, 2)
    response = UrlCheckResponse(
        url=payload.url,
        verdict=result["verdict"],
        confidence=round(result["confidence"], 4),
        model_version=result["model_version"],
        reason_codes=result["reason_codes"],
        features=result["features"] if payload.include_features else None,
        cached=False,
        latency_ms=elapsed,
    )

    # cache: longer TTL for known-good, shorter for unknown/suspicious
    ttl = (
        settings.cache_ttl_known_good_seconds
        if response.verdict == "legitimate"
        else settings.cache_ttl_unknown_seconds
    )
    await cache.set(
        cache_key,
        response.model_dump(exclude={"features"}),
        ttl=ttl,
    )

    # async-persist
    verdict_store.record(
        target_type="url",
        target_hash=target_hash,
        display_target=payload.url,
        verdict=response.verdict,
        confidence=response.confidence,
        model_version=response.model_version,
        reason_codes=[rc.model_dump() for rc in response.reason_codes],
        cached=False,
    )
    await _persist_verdict(
        target_type="url",
        target_hash=target_hash,
        org_id=org_id,
        verdict=response.verdict,
        confidence=str(response.confidence),
        model_version=response.model_version,
        reason_codes=[rc.model_dump() for rc in response.reason_codes],
    )

    return response


@router.post("/batch", response_model=UrlBatchResponse, status_code=202)
async def check_url_batch(
    payload: UrlBatchRequest,
    org_id: Annotated[str, Depends(api_key_auth)],
) -> UrlBatchResponse:
    """In production, this would enqueue to Kafka/Celery and return a job_id."""
    job_id = uuid.uuid4().hex
    logger.info("batch accepted", extra={"job_id": job_id, "n_urls": len(payload.urls), "org_id": org_id})
    return UrlBatchResponse(job_id=job_id, accepted=len(payload.urls))


async def _persist_verdict(**kwargs) -> None:
    """Fire-and-forget persistence. Errors are logged, never raised."""
    def _do():
        with session_scope() as s:
            if s is None:
                return
            s.add(Verdict(**kwargs))
    try:
        _do()
    except Exception as exc:
        logger.warning("verdict persist failed: %s", exc)
