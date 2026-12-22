"""
AuthN/AuthZ: API keys (hashed in DB) + JWT for dashboard users.
"""
from __future__ import annotations
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from passlib.context import CryptContext

from .config import get_settings

settings = get_settings()
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")


# --------- API Key (programmatic) ---------
def hash_api_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str]:
    """Returns (raw_key, hashed_key). The raw key is shown to the user ONCE."""
    raw = "pdsk_" + secrets.token_urlsafe(32)
    return raw, hash_api_key(raw)


# --------- JWT (dashboard users) ---------
def create_access_token(subject: str, extra_claims: dict | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_access_ttl_minutes)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:
        raise HTTPException(status_code=401, detail=f"Invalid token: {exc}") from exc


# --------- Dependencies ---------
async def api_key_auth(x_api_key: Annotated[str | None, Header()] = None) -> str:
    """
    Returns the org_id associated with the API key.
    Demo implementation: any key starting with 'pdsk_' is accepted and bound
    to a default org. In production, look up `hashed_key` in `api_keys` table.
    """
    if not x_api_key or not x_api_key.startswith("pdsk_"):
        raise HTTPException(status_code=401, detail="Missing or invalid X-API-Key header")
    # demo: derive a stable org from the hash
    return hashlib.sha256(x_api_key.encode()).hexdigest()[:36]


async def jwt_user(authorization: Annotated[str | None, Header()] = None) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.split(" ", 1)[1]
    return decode_token(token)


def require_scopes(required: list[str]):
    async def _checker(claims: Annotated[dict, Depends(jwt_user)]) -> dict:
        scopes = set(claims.get("scopes", []))
        if not scopes.issuperset(required):
            raise HTTPException(status_code=403, detail="Insufficient scope")
        return claims
    return _checker
