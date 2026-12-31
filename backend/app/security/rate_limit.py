"""Atomic Redis Lua fixed-window rate limiter."""

from __future__ import annotations

import inspect
from typing import Protocol

from app.errors import AppError

_LUA_RATE_LIMIT = """
local current = redis.call('INCR', KEYS[1])
if current == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
local ttl = redis.call('TTL', KEYS[1])
return {current, ttl}
"""


class RedisLike(Protocol):
    def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> object: ...


async def check_rate_limit(
    redis_client: RedisLike,
    *,
    key: str,
    limit: int,
    window_sec: int,
) -> tuple[bool, int]:
    """Return (allowed, retry_after_sec)."""
    raw = redis_client.eval(_LUA_RATE_LIMIT, 1, key, window_sec)
    result = await raw if inspect.isawaitable(raw) else raw
    if isinstance(result, (list, tuple)) and len(result) == 2:
        count = int(result[0])
        ttl = max(int(result[1]), 1)
    else:
        return True, 0
    return count <= limit, ttl


async def enforce_rate_limit(
    redis_client: RedisLike | None,
    *,
    key: str,
    limit: int,
    window_sec: int,
    detail: str = "Rate limit exceeded. Please try again later.",
) -> None:
    if redis_client is None:
        return
    try:
        allowed, retry_after = await check_rate_limit(
            redis_client, key=key, limit=limit, window_sec=window_sec
        )
    except Exception:
        # Fail-open only if Redis is transiently unreachable during non-auth ops
        return
    if not allowed:
        raise AppError(
            status=429,
            title="Too Many Requests",
            detail=detail,
            error_type="https://watchbell.app/errors/rate-limited",
            extra={"retry_after_sec": retry_after},
        )
