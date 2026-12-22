"""
Auth router: dashboard JWT issuance (demo).
In production this would integrate with Auth0 / Keycloak via OIDC.
"""
from __future__ import annotations
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from ..core.config import get_settings
from ..core.security import create_access_token, decode_token, jwt_user
from ..schemas.models import TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/token", response_model=TokenResponse)
async def issue_token(payload: dict) -> TokenResponse:
    """Demo token issuance. Replace with real OIDC code-flow in production."""
    username = payload.get("username", "demo@phish.dev")
    scopes = payload.get("scopes", ["url:check", "email:check", "feedback:write", "admin"])
    if not username:
        raise HTTPException(status_code=400, detail="username required")
    token = create_access_token(username, extra_claims={"scopes": scopes})
    return TokenResponse(access_token=token, expires_in=settings.jwt_access_ttl_minutes * 60)


@router.get("/me")
async def me(user: Annotated[dict, Depends(jwt_user)]) -> dict:
    return {"user": user.get("sub"), "scopes": user.get("scopes", [])}
