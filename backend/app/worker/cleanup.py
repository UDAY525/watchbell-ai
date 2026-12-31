"""Periodic cleanup job: TTL expiry (Edge Case #3), daily quota reset, token purge."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import CursorResult, delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session_factory
from app.models import RefreshToken, User, Watch

logger = logging.getLogger(__name__)


async def expire_overdue_watches(db: AsyncSession, *, now: datetime | None = None) -> int:
    current = now or datetime.now(timezone.utc)
    result = await db.execute(
        update(Watch)
        .where(
            Watch.status == "ACTIVE",
            Watch.expires_at <= current,
        )
        .values(status="EXPIRED", locked_until=None)
    )
    return int(result.rowcount or 0) if isinstance(result, CursorResult) else 0


async def reset_stale_daily_quotas(db: AsyncSession, *, now: datetime | None = None) -> int:
    today = (now or datetime.now(timezone.utc)).date()
    result = await db.execute(
        update(User)
        .where(User.quota_reset_date < today)
        .values(
            daily_search_used=0,
            daily_direct_used=0,
            daily_llm_used=0,
            daily_email_used=0,
            quota_reset_date=today,
        )
    )
    return int(result.rowcount or 0) if isinstance(result, CursorResult) else 0


async def purge_expired_refresh_tokens(
    db: AsyncSession, *, now: datetime | None = None
) -> int:
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=1)
    result = await db.execute(
        delete(RefreshToken).where(RefreshToken.expires_at <= cutoff)
    )
    return int(result.rowcount or 0) if isinstance(result, CursorResult) else 0


async def run_cleanup() -> dict[str, int]:
    factory = get_session_factory()
    async with factory() as db:
        expired = await expire_overdue_watches(db)
        quotas = await reset_stale_daily_quotas(db)
        tokens = await purge_expired_refresh_tokens(db)
        await db.commit()
    if expired or quotas or tokens:
        logger.info(
            "Cleanup complete: expired_watches=%d quotas_reset=%d tokens_purged=%d",
            expired,
            quotas,
            tokens,
        )
    return {
        "expired_watches": expired,
        "quotas_reset": quotas,
        "tokens_purged": tokens,
    }
