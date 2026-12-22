"""
Redis cache for hot verdicts. Falls back to in-process LRU if Redis is down.
"""
from __future__ import annotations
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Optional

from .config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


class _InProcCache:
    def __init__(self, maxsize: int = 10000) -> None:
        self._data: "OrderedDict[str, tuple[float, str]]" = OrderedDict()
        self._maxsize = maxsize

    def get(self, key: str) -> Optional[dict]:
        if key not in self._data:
            return None
        expires_at, payload = self._data[key]
        if expires_at < time.time():
            self._data.pop(key, None)
            return None
        self._data.move_to_end(key)
        return json.loads(payload)

    def set(self, key: str, value: Any, ttl: int) -> None:
        self._data[key] = (time.time() + ttl, json.dumps(value, default=str))
        self._data.move_to_end(key)
        if len(self._data) > self._maxsize:
            self._data.popitem(last=False)


_inproc = _InProcCache()


class VerdictCache:
    def __init__(self) -> None:
        self._redis = None

    async def _get_redis(self):
        if self._redis is None:
            try:
                import redis.asyncio as aioredis
                self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            except Exception as exc:
                logger.debug("Redis init failed: %s", exc)
                self._redis = False
        return self._redis if self._redis else None

    async def get(self, key: str) -> Optional[dict]:
        r = await self._get_redis()
        if r is not None:
            try:
                payload = await r.get(f"v:{key}")
                if payload:
                    return json.loads(payload)
            except Exception as exc:
                logger.debug("Redis get failed, using in-proc: %s", exc)
        return _inproc.get(key)

    async def set(self, key: str, value: dict, ttl: int) -> None:
        r = await self._get_redis()
        if r is not None:
            try:
                await r.set(f"v:{key}", json.dumps(value, default=str), ex=ttl)
                return
            except Exception as exc:
                logger.debug("Redis set failed, using in-proc: %s", exc)
        _inproc.set(key, value, ttl)


cache = VerdictCache()
