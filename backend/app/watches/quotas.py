"""Per-user tier limits, quota estimation, and global circuit breaker helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.service import ensure_quota_date
from app.config import get_settings
from app.errors import AppError
from app.models import ProviderUsageMonthly, User

MIN_INTERVAL_SEC = {
    "FREE": {
        "RSS_FEED": 600,     # 10 min
        "DIRECT_URL": 600,   # 10 min
        "WEB_SEARCH": 300,   # 5 min burst (max 4h TTL), standard 15 min
    },
    "PRO": {
        "RSS_FEED": 120,
        "DIRECT_URL": 120,
        "WEB_SEARCH": 120,
    },
    "BYOK": {
        "RSS_FEED": 120,
        "DIRECT_URL": 120,
        "WEB_SEARCH": 60,
    },
}

MAX_TTL_HOURS_BY_INTERVAL = (
    # (max_interval_exclusive_sec, max_ttl_hours)
    (900, 8),         # < 15 min -> max 8h TTL (burst cap)
    (3600 + 1, 168),  # 15m - 1h -> max 7d TTL
    (86400 * 7, 2160) # > 1h     -> max 90d TTL
)


def has_byok_search(user: User) -> bool:
    return bool(user.byok_search_key_enc)


def has_byok_llm(user: User) -> bool:
    return bool(user.byok_llm_key_enc)


def effective_tier(user: User, source_type: str) -> str:
    if source_type == "WEB_SEARCH" and has_byok_search(user):
        return "BYOK"
    return user.plan_tier


def estimate_daily_checks(check_interval_sec: int) -> int:
    return max(1, (86400 + check_interval_sec - 1) // check_interval_sec)


def max_ttl_hours_for(interval_sec: int, *, tier: str, source_type: str) -> int:
    if tier == "PRO":
        return 24 * 180
    if tier == "BYOK":
        return 24 * 365
    if source_type == "WEB_SEARCH" and interval_sec < 900:
        # Burst web search strictly capped at 4h TTL on FREE plan
        return 4
    for threshold, max_hrs in MAX_TTL_HOURS_BY_INTERVAL:
        if interval_sec < threshold:
            return max_hrs
    return 24 * 90


def enforce_watch_creation_rules(
    *,
    user: User,
    source_type: str,
    check_interval_sec: int,
    ttl_hours: int,
    active_count: int,
    active_burst_search_count: int,
) -> datetime:
    """Validate tier caps, min intervals, and mandatory TTL. Returns validated expires_at."""
    tier = effective_tier(user, source_type)
    max_active = 50 if tier == "BYOK" else (25 if tier == "PRO" else 5)
    if active_count >= max_active:
        raise AppError(
            status=403,
            title="Active Watch Limit Reached",
            detail=f"Your {tier} plan allows up to {max_active} active watches.",
            error_type="https://watchbell.app/errors/watch-limit",
        )

    min_sec = MIN_INTERVAL_SEC.get(tier, MIN_INTERVAL_SEC["FREE"]).get(source_type, 900)
    if check_interval_sec < min_sec:
        raise AppError(
            status=400,
            title="Interval Too Short",
            detail=(
                f"Minimum check interval for {source_type} on {tier} plan is "
                f"{min_sec // 60} minute(s)."
            ),
            error_type="https://watchbell.app/errors/interval-limit",
        )

    if (
        tier == "FREE"
        and source_type == "WEB_SEARCH"
        and check_interval_sec < 900
        and active_burst_search_count >= 1
    ):
        raise AppError(
            status=403,
            title="Burst Watch Limit Reached",
            detail="FREE plan allows at most 1 live WEB_SEARCH watch faster than 15 minutes.",
            error_type="https://watchbell.app/errors/burst-limit",
        )

    max_ttl = max_ttl_hours_for(check_interval_sec, tier=tier, source_type=source_type)
    clamped_ttl = max(1, min(ttl_hours, max_ttl))
    return datetime.now(timezone.utc) + timedelta(hours=clamped_ttl)


def current_month_key(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return dt.strftime("%Y-%m")


async def check_circuit_breaker(
    db: AsyncSession,
    *,
    provider_name: str,
    monthly_limit: int,
) -> bool:
    """Return True if request is ALLOWED, False if global circuit breaker tripped (>=80%)."""
    settings = get_settings()
    mkey = current_month_key()
    row = await db.get(ProviderUsageMonthly, (mkey, provider_name))
    if row is None:
        return True
    limit = row.monthly_limit if row.monthly_limit > 0 else monthly_limit
    if limit <= 0:
        return False
    return (row.request_count / limit) < settings.circuit_breaker_threshold


async def increment_provider_usage(
    db: AsyncSession,
    *,
    provider_name: str,
    monthly_limit: int,
) -> ProviderUsageMonthly:
    mkey = current_month_key()
    stmt = select(ProviderUsageMonthly).where(
        ProviderUsageMonthly.month_key == mkey,
        ProviderUsageMonthly.provider_name == provider_name,
    )
    row = (await db.execute(stmt)).scalar_one_or_none()
    if row is None:
        row = ProviderUsageMonthly(
            month_key=mkey,
            provider_name=provider_name,
            request_count=1,
            monthly_limit=monthly_limit,
        )
        db.add(row)
        # Flush immediately so a second increment in the same transaction updates this row
        await db.flush()
    else:
        row.request_count += 1
        if monthly_limit > 0:
            row.monthly_limit = monthly_limit
    return row


def user_can_run_source_check(user: User, source_type: str) -> bool:
    ensure_quota_date(user)
    if source_type == "WEB_SEARCH":
        if has_byok_search(user):
            return True
        return user.daily_search_used < user.daily_search_limit
    return user.daily_direct_used < user.daily_direct_limit


def user_can_run_llm_check(user: User) -> bool:
    ensure_quota_date(user)
    if has_byok_llm(user):
        return True
    return user.daily_llm_used < user.daily_llm_limit
