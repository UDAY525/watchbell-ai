"""Async Redis client lifecycle helper.

Supports rediss:// TLS automatically (required by Upstash Redis).
Validates URL scheme on initialization.
"""

from __future__ import annotations

import redis.asyncio as aioredis

from app.config import get_settings, validate_redis_url

_redis_client: aioredis.Redis | None = None


def create_redis_client(url: str) -> aioredis.Redis:
    clean_url = validate_redis_url(url)
    return aioredis.from_url(
        clean_url,
        encoding="utf-8",
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=3,
        health_check_interval=30,
    )


def get_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = create_redis_client(settings.redis_url)
    return _redis_client


def set_redis_override(client: aioredis.Redis | None) -> None:
    global _redis_client
    _redis_client = client


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
    _redis_client = None
