"""WatchBell FastAPI application entrypoint.

Applies Section 9 lessons from day 1:
- /health NEVER dials external services (SMTP, Redis, Search, LLM).
- /ready checks Postgres only with a short 2s timeout.
- Strict CORS with exact trimmed origins and allow_credentials=True.
- Zero Base.metadata.create_all() calls anywhere in app startup.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.alerts.router import router as alerts_router
from app.auth.router import router as auth_router
from app.config import get_settings
from app.db import dispose_engine, get_engine
from app.errors import register_exception_handlers
from app.events.router import router as events_router
from app.push.router import router as push_router
from app.redis_client import close_redis
from app.users.router import router as users_router
from app.watches.router import router as watches_router
from app.worker.runner import worker_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    stop_event = asyncio.Event()
    worker_task: asyncio.Task[None] | None = None

    if settings.worker_enabled and settings.app_env != "test":
        worker_task = asyncio.create_task(worker_loop(stop_event))

    try:
        yield
    finally:
        stop_event.set()
        if worker_task is not None:
            try:
                await asyncio.wait_for(worker_task, timeout=5.0)
            except TimeoutError:
                worker_task.cancel()
        await close_redis()
        await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="WatchBell API",
        description="Natural-language web event watcher — Set it once. Know the moment it happens.",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
    )

    register_exception_handlers(app)

    @app.get("/health", tags=["health"])
    async def health() -> dict[str, str]:
        """Fast liveness check — NEVER dials SMTP, Redis, Search, or LLM."""
        return {"status": "ok"}

    @app.get("/ready", tags=["health"], response_model=None)
    async def ready() -> JSONResponse:
        """Readiness check: verifies Postgres connectivity only (2s timeout)."""
        try:
            engine = get_engine()
            async with asyncio.timeout(2.0):
                async with engine.connect() as conn:
                    await conn.execute(text("SELECT 1"))
            return JSONResponse(status_code=200, content={"status": "ready"})
        except Exception as exc:
            logger.warning("Readiness check failed: %s", exc)
            return JSONResponse(
                status_code=503,
                content={"status": "unavailable", "detail": "Database unreachable"},
            )

    app.include_router(auth_router)
    app.include_router(users_router)
    app.include_router(watches_router)
    app.include_router(alerts_router)
    app.include_router(push_router)
    app.include_router(events_router)

    return app


app = create_app()
