"""
Email checking endpoint.
"""
from __future__ import annotations
import hashlib
import json
import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends

from ..core.cache import cache
from ..core.rate_limit import enforce_rate_limit
from ..core.security import api_key_auth
from ..core.verdict_store import verdict_store
from ..ml.predictor import registry
from ..schemas.models import EmailCheckRequest, EmailCheckResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/check/email", tags=["email"])


@router.post("", response_model=EmailCheckResponse)
async def check_email(
    payload: EmailCheckRequest,
    org_id: Annotated[str, Depends(api_key_auth)],
    _rl: Annotated[None, Depends(enforce_rate_limit)],
) -> EmailCheckResponse:
    t0 = time.perf_counter()
    fingerprint_src = json.dumps(
        {
            "subject": payload.subject,
            "sender": payload.sender,
            "body": payload.body,
            "reply_to": payload.reply_to,
        },
        sort_keys=True,
    )
    target_hash = hashlib.sha256(fingerprint_src.encode()).hexdigest()

    cache_key = f"email:{target_hash}"
    display_target = f"[Email] {payload.subject or '(no subject)'} — {payload.sender or 'unknown'}"
    cached = await cache.get(cache_key)
    if cached:
        verdict_store.record(
            target_type="email",
            target_hash=target_hash,
            display_target=display_target,
            verdict=cached["verdict"],
            confidence=cached["confidence"],
            model_version=cached["model_version"],
            reason_codes=cached.get("reason_codes", []),
            cached=True,
        )
        return EmailCheckResponse(**cached)

    result = registry.predict_email(payload.model_dump())
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    response = EmailCheckResponse(
        verdict=result["verdict"],
        confidence=round(result["confidence"], 4),
        model_version=result["model_version"],
        reason_codes=result["reason_codes"],
        header_score=result.get("header_score", 0.0),
        body_score=result.get("body_score", 0.0),
    )
    await cache.set(cache_key, response.model_dump(), ttl=900)
    verdict_store.record(
        target_type="email",
        target_hash=target_hash,
        display_target=display_target,
        verdict=response.verdict,
        confidence=response.confidence,
        model_version=response.model_version,
        reason_codes=[rc.model_dump() for rc in response.reason_codes],
        cached=False,
    )
    logger.info("email checked", extra={"latency_ms": elapsed_ms, "verdict": response.verdict})
    return response
