"""
Analyst feedback endpoint - the active learning loop.
Every analyst override feeds the next retraining dataset.
"""
from __future__ import annotations
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..core.db import AnalystFeedback, Verdict, session_scope
from ..core.rate_limit import enforce_rate_limit
from ..core.security import jwt_user
from ..core.verdict_store import verdict_store
from ..schemas.models import FeedbackRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", status_code=201)
async def submit_feedback(
    payload: FeedbackRequest,
    _user: Annotated[dict, Depends(jwt_user)],
    _rl: Annotated[None, Depends(enforce_rate_limit)],
) -> dict:
    # Always update the in-memory store so the dashboard reflects feedback immediately.
    verdict_store.apply_feedback(payload.target_hash, payload.corrected_label)
    # In dev/no-DB mode, just queue in memory.
    try:
        with session_scope() as s:
            if s is None:
                logger.info("feedback (no-db): %s", payload.model_dump())
                return {"status": "queued", "queue": "memory"}
            verdict_id = None
            v = (
                s.query(Verdict)
                .filter(Verdict.target_hash == payload.target_hash)
                .order_by(Verdict.id.desc())
                .first()
            )
            if v:
                verdict_id = v.id
            s.add(AnalystFeedback(
                verdict_id=verdict_id,
                target_type=payload.target_type,
                target_hash=payload.target_hash,
                corrected_label=payload.corrected_label,
                notes=payload.notes,
            ))
        logger.info("feedback recorded", extra={"target_type": payload.target_type, "label": payload.corrected_label})
        return {"status": "queued_for_retrain"}
    except HTTPException:
        raise
    except Exception as exc:
        # If DB is down in this env, don't 500 — queue the feedback in memory.
        logger.warning("feedback persist failed, queueing in memory: %s", exc)
        return {"status": "queued", "queue": "memory", "warning": "db unavailable"}
