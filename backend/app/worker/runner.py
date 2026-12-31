"""Async polling worker with FOR UPDATE SKIP LOCKED lease claiming (Edge Case #9)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session_factory
from app.models import Watch
from app.worker.cleanup import run_cleanup
from app.worker.pipeline import execute_watch_check

logger = logging.getLogger(__name__)


async def claim_due_watches(
    db: AsyncSession,
    *,
    batch_size: int = 10,
    lease_sec: int = 120,
    now: datetime | None = None,
) -> list[uuid.UUID]:
    """Atomically claim due watches using FOR UPDATE SKIP LOCKED (PostgreSQL)
    and a locked_until lease to prevent multi-instance duplicate polling.
    """
    current = now or datetime.now(timezone.utc)
    lease_until = current + timedelta(seconds=lease_sec)

    stmt = (
        select(Watch)
        .where(
            Watch.status == "ACTIVE",
            Watch.next_check_at <= current,
            or_(Watch.locked_until.is_(None), Watch.locked_until <= current),
        )
        .order_by(Watch.next_check_at.asc())
        .limit(batch_size)
    )

    dialect_name = db.bind.dialect.name if db.bind is not None else "postgresql"
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update(skip_locked=True)

    result = await db.execute(stmt)
    watches = list(result.scalars().all())
    if not watches:
        return []

    claimed_ids: list[uuid.UUID] = []
    for watch in watches:
        watch.locked_until = lease_until
        claimed_ids.append(watch.id)

    await db.commit()
    return claimed_ids


async def run_worker_tick(*, batch_size: int | None = None) -> int:
    settings = get_settings()
    factory = get_session_factory()
    async with factory() as claim_db:
        claimed_ids = await claim_due_watches(
            claim_db,
            batch_size=batch_size or settings.worker_batch_size,
            lease_sec=settings.worker_lease_sec,
        )

    processed = 0
    for watch_id in claimed_ids:
        try:
            async with factory() as run_db:
                await execute_watch_check(run_db, watch_id=watch_id)
                processed += 1
        except Exception as exc:
            logger.exception("Worker error checking watch %s: %s", watch_id, exc)
    return processed


async def worker_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    logger.info(
        "WatchBell worker loop started (poll=%ss, batch=%s)",
        settings.worker_poll_interval_sec,
        settings.worker_batch_size,
    )
    last_cleanup = 0.0
    while not stop_event.is_set():
        try:
            now_mono = asyncio.get_running_loop().time()
            if now_mono - last_cleanup >= settings.cleanup_interval_sec:
                await run_cleanup()
                last_cleanup = now_mono

            count = await run_worker_tick()
            if count:
                logger.info("Worker tick processed %d watch(es).", count)
        except Exception as exc:
            logger.warning("Worker loop iteration failed: %s", exc)

        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(
                stop_event.wait(), timeout=settings.worker_poll_interval_sec
            )
    logger.info("WatchBell worker loop stopped.")
