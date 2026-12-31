"""Pytest fixtures with strict test DB isolation and in-memory async Redis fake.

CRITICAL (Section 9 Lesson #10): NEVER connect to or TRUNCATE the local dev database!
Uses TEST_DATABASE_URL (must include 'test' in the DB name) when provided, otherwise
creates an isolated temporary SQLite file via aiosqlite that is deleted after the session.
"""

from __future__ import annotations

import asyncio
import os
import tempfile
import time
from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Set isolated test env BEFORE importing app modules
os.environ["APP_ENV"] = "test"
os.environ["WORKER_ENABLED"] = "false"
os.environ["SEARCH_PROVIDER"] = "gemini_grounding"
os.environ["LLM_PROVIDER"] = "gemini"
os.environ["EMAIL_PROVIDER"] = "resend"
os.environ["SMS_PROVIDER"] = "twilio"
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["TWILIO_ACCOUNT_SID"] = ""
os.environ["TWILIO_AUTH_TOKEN"] = ""
os.environ["TWILIO_FROM_NUMBER"] = ""
os.environ["RESEND_API_KEY"] = ""
os.environ["RAZORPAY_KEY_ID"] = ""
os.environ["RAZORPAY_KEY_SECRET"] = ""
os.environ["RAZORPAY_WEBHOOK_SECRET"] = ""
os.environ["REDIS_URL"] = "redis://localhost:6379/15"
os.environ["JWT_SECRET"] = "test-secret-key-that-is-definitely-over-32-bytes-long!"

from app import db as app_db  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.providers.llm.factory import set_llm_provider_override  # noqa: E402
from app.providers.search.factory import set_search_provider_override  # noqa: E402
from app.redis_client import set_redis_override  # noqa: E402


class FakePubSub:
    def __init__(self) -> None:
        self.channels: set[str] = set()
        self.queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()

    async def subscribe(self, *channels: str) -> None:
        self.channels.update(channels)

    async def unsubscribe(self, *channels: str) -> None:
        for ch in channels:
            self.channels.discard(ch)

    async def get_message(
        self, ignore_subscribe_messages: bool = True, timeout: float = 0.1
    ) -> dict[str, Any] | None:
        try:
            return await asyncio.wait_for(self.queue.get(), timeout=timeout)
        except TimeoutError:
            return None

    async def aclose(self) -> None:
        self.channels.clear()


class FakeAsyncRedis:
    """Minimal async Redis fake supporting GET/SET/DELETE/GETDEL/EVAL/PUBLISH/PUBSUB."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, float | None]] = {}
        self._counters: dict[str, tuple[int, float | None]] = {}
        self.published: list[tuple[str, str]] = []
        self._subscribers: list[FakePubSub] = []

    def _is_expired(self, exp: float | None) -> bool:
        return exp is not None and time.monotonic() >= exp

    async def get(self, key: str) -> str | None:
        item = self._store.get(key)
        if item is None:
            return None
        val, exp = item
        if self._is_expired(exp):
            self._store.pop(key, None)
            return None
        return val

    async def set(self, key: str, value: str, ex: int | None = None) -> bool:
        exp = time.monotonic() + ex if ex is not None else None
        self._store[key] = (value, exp)
        return True

    async def delete(self, key: str) -> int:
        existed = key in self._store or key in self._counters
        self._store.pop(key, None)
        self._counters.pop(key, None)
        return 1 if existed else 0

    async def getdel(self, key: str) -> str | None:
        val = await self.get(key)
        if val is not None:
            self._store.pop(key, None)
        return val

    async def eval(self, script: str, numkeys: int, *keys_and_args: str | int) -> list[int]:
        key = str(keys_and_args[0])
        window_sec = int(keys_and_args[1])
        now = time.monotonic()
        existing = self._counters.get(key)
        if existing is None or self._is_expired(existing[1]):
            count = 1
            exp = now + window_sec
        else:
            count = existing[0] + 1
            exp = existing[1] if existing[1] is not None else now + window_sec
        self._counters[key] = (count, exp)
        ttl = max(1, int(exp - now))
        return [count, ttl]

    async def publish(self, channel: str, message: str) -> int:
        self.published.append((channel, message))
        count = 0
        for sub in self._subscribers:
            if channel in sub.channels:
                await sub.queue.put({"type": "message", "channel": channel, "data": message})
                count += 1
        return count

    def pubsub(self) -> FakePubSub:
        ps = FakePubSub()
        self._subscribers.append(ps)
        return ps

    async def aclose(self) -> None:
        pass


@pytest_asyncio.fixture(scope="function")
async def fake_redis() -> AsyncGenerator[FakeAsyncRedis, None]:
    r = FakeAsyncRedis()
    set_redis_override(r)  # type: ignore[arg-type]
    yield r
    set_redis_override(None)


@pytest_asyncio.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    test_pg_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    temp_file: Path | None = None

    if test_pg_url:
        if "test" not in test_pg_url.lower():
            raise RuntimeError(
                f"Refusing to run tests against non-test DATABASE_URL: {test_pg_url}"
            )
        url = test_pg_url
    else:
        fd, path_str = tempfile.mkstemp(prefix="watchbell_test_", suffix=".db")
        os.close(fd)
        temp_file = Path(path_str)
        url = f"sqlite+aiosqlite:///{temp_file.as_posix()}"

    get_settings.cache_clear()
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()

    engine = create_async_engine(url, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    app_db._engine = engine
    app_db._session_factory = factory

    try:
        async with factory() as session:
            yield session
    finally:
        set_search_provider_override(None)
        set_llm_provider_override(None)
        await engine.dispose()
        app_db._engine = None
        app_db._session_factory = None
        if temp_file and temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass


@pytest_asyncio.fixture(scope="function")
async def client(
    db_session: AsyncSession, fake_redis: FakeAsyncRedis
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


async def register_and_login(
    client: AsyncClient,
    *,
    email: str = "alice@example.com",
    password: str = "StrongPass!123",
    display_name: str = "Alice",
) -> tuple[str, dict[str, str]]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "display_name": display_name,
            "timezone": "Asia/Kolkata",
        },
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return token, {"Authorization": f"Bearer {token}"}
