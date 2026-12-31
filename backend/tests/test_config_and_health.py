"""Tests for config fail-fast validators, /health, OpenAPI /docs, and SSE tickets."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.config import Settings, normalize_postgres_url, validate_redis_url
from tests.conftest import register_and_login


def test_normalize_neon_postgres_url() -> None:
    raw = "postgresql://user:pass@ep-cool-pooler.neon.tech/neondb?sslmode=require&channel_binding=require"
    normalized = normalize_postgres_url(raw)
    assert normalized.startswith("postgresql+asyncpg://")
    assert "channel_binding" not in normalized
    assert "ssl=require" in normalized


def test_validate_redis_url_catches_upstash_traps() -> None:
    assert validate_redis_url("rediss://default:tok@abc.upstash.io:6379") == (
        "rediss://default:tok@abc.upstash.io:6379"
    )
    with pytest.raises(ValueError, match="rediss://"):
        validate_redis_url("https://abc.upstash.io")
    with pytest.raises(ValueError, match="duplicated"):
        validate_redis_url("rediss://default:tok@abc.upstash.io.upstash.io:6379")


def test_prod_rejects_placeholder_jwt_secret() -> None:
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(
            app_env="prod",
            jwt_secret="dev-only-change-me-please-use-at-least-32-random-bytes-in-production",
            cookie_secure=True,
            cookie_samesite="none",
        )


def test_prod_rejects_short_jwt_secret() -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        Settings(
            app_env="prod",
            jwt_secret="too-short-secret",
            cookie_secure=True,
            cookie_samesite="none",
        )


def test_cors_forbids_wildcard() -> None:
    with pytest.raises(ValueError, match="must not contain"):
        Settings(cors_origins="*")


@pytest.mark.asyncio
async def test_health_and_openapi_docs(client: AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    docs = await client.get("/openapi.json")
    assert docs.status_code == 200
    paths = docs.json()["paths"]
    assert "/api/v1/watches/parse" in paths
    assert "/api/v1/alerts/action/{token}" in paths
    assert "/api/v1/events/ticket" in paths
    assert "/api/v1/events/stream" in paths


@pytest.mark.asyncio
async def test_sse_invalid_ticket_returns_401_json_with_event_stream_accept(
    client: AsyncClient,
) -> None:
    # Browser EventSource sends Accept: text/event-stream — must return 401 JSON (no 406!)
    r = await client.get(
        "/api/v1/events/stream?ticket=bogus-ticket",
        headers={"Accept": "text/event-stream"},
    )
    assert r.status_code == 401
    assert "json" in r.headers.get("content-type", "")


@pytest.mark.asyncio
async def test_sse_ticket_is_single_use(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, email="sse@example.com")
    ticket_resp = await client.post("/api/v1/events/ticket", headers=headers)
    assert ticket_resp.status_code == 200
    ticket = ticket_resp.json()["ticket"]

    # First consumption succeeds in consuming key via GETDEL (use fake redis directly to avoid hanging open stream)
    from app.redis_client import get_redis
    from app.security.crypto import sha256_hex

    redis = get_redis()
    consumed = await redis.getdel(f"sse:ticket:{sha256_hex(ticket)}")
    assert consumed is not None

    # Replay of same ticket fails with 401 JSON
    replay = await client.get(
        f"/api/v1/events/stream?ticket={ticket}",
        headers={"Accept": "text/event-stream"},
    )
    assert replay.status_code == 401
