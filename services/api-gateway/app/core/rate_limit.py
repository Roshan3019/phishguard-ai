"""
Token-bucket rate limiting backed by Redis (atomic Lua script).
Falls back to in-process limiter if Redis is unavailable — never blocks
the request path catastrophically.
"""
from __future__ import annotations
import time
from collections import defaultdict
from typing import Annotated

from fastapi import Header, HTTPException, Request

from .config import get_settings

settings = get_settings()

_LUA = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_per_sec = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local requested = tonumber(ARGV[4])

local bucket = redis.call('HMGET', key, 'tokens', 'ts')
local tokens = tonumber(bucket[1]) or capacity
local ts = tonumber(bucket[2]) or now
local delta = math.max(0, now - ts)
tokens = math.min(capacity, tokens + delta * refill_per_sec)

local allowed = 0
if tokens >= requested then
  tokens = tokens - requested
  allowed = 1
end
redis.call('HMSET', key, 'tokens', tokens, 'ts', now)
redis.call('EXPIRE', key, 60)
return {allowed, tokens}
"""


class _InProcLimiter:
    def __init__(self) -> None:
        self._buckets: dict[str, tuple[float, float]] = defaultdict(lambda: (settings.rate_limit_per_minute, time.time()))

    def take(self, key: str, tokens: float = 1.0) -> bool:
        cap = settings.rate_limit_per_minute
        refill = cap / 60.0
        t, last = self._buckets[key]
        t = min(cap, t + (time.time() - last) * refill)
        if t >= tokens:
            t -= tokens
            self._buckets[key] = (t, time.time())
            return True
        self._buckets[key] = (t, time.time())
        return False


_inproc = _InProcLimiter()


async def enforce_rate_limit(
    request: Request,
    x_api_key: Annotated[str | None, Header()] = None,
):
    """Rate-limit a request by API key (or IP if no key provided).
    Soft-fails open on infrastructure errors so we never block the request
    path catastrophically.
    """
    ident = x_api_key or (request.client.host if request.client else "anon")
    key = f"rl:{ident}"
    try:
        # lazy import so unit tests don't require Redis
        import redis.asyncio as aioredis
        r = aioredis.from_url(settings.redis_url, decode_responses=True)
        try:
            allowed, _remaining = await r.eval(
                _LUA, 1, key,
                settings.rate_limit_burst,
                settings.rate_limit_per_minute / 60.0,
                time.time(), 1,
            )
            if not int(allowed):
                raise HTTPException(status_code=429, detail="Rate limit exceeded")
        finally:
            await r.aclose()
    except HTTPException:
        raise
    except Exception:
        # graceful degradation: in-process limiter
        if not _inproc.take(key):
            raise HTTPException(status_code=429, detail="Rate limit exceeded (fallback)")
