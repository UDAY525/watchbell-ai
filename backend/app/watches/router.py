"""Watches API endpoints: parse, create, list, detail, update, check-now, keep-watching, delete."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.router import get_current_user
from app.auth.service import ensure_quota_date
from app.db import get_db
from app.errors import AppError
from app.models import User, Watch, WatchCheckRun
from app.providers.llm.factory import get_llm_provider
from app.redis_client import get_redis
from app.security.crypto import decrypt_secret
from app.security.rate_limit import enforce_rate_limit
from app.security.ssrf import validate_url_ssrf
from app.watches.quotas import (
    effective_tier,
    enforce_watch_creation_rules,
    estimate_daily_checks,
    has_byok_search,
    max_ttl_hours_for,
)
from app.watches.schemas import (
    AuditedSource,
    CheckRunResponse,
    CreateWatchRequest,
    KeepWatchingRequest,
    ParseWatchRequest,
    ParseWatchResponse,
    QuotaEstimate,
    UpdateWatchRequest,
    WatchDetailResponse,
    WatchListResponse,
    WatchResponse,
)
from app.worker.pipeline import execute_watch_check

VALID_STATUSES = frozenset({"ACTIVE", "PAUSED", "TRIGGERED", "EXPIRED", "ARCHIVED", "ERROR"})
VALID_CATEGORIES = frozenset({"SPORTS", "EXAMS", "NEWS", "MEETINGS", "PRICE", "GENERAL"})

router = APIRouter(prefix="/api/v1/watches", tags=["watches"])


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _serialize_watch(w: Watch) -> WatchResponse:
    return WatchResponse(
        id=w.id,
        title=w.title,
        user_prompt=w.user_prompt,
        source_type=w.source_type,  # type: ignore[arg-type]
        search_query=w.search_query,
        target_url=w.target_url,
        condition_text=w.condition_text,
        category=w.category,  # type: ignore[arg-type]
        status=w.status,  # type: ignore[arg-type]
        mode=w.mode,  # type: ignore[arg-type]
        check_interval_sec=w.check_interval_sec,
        freshness_window_hrs=w.freshness_window_hrs,
        confidence_threshold=float(w.confidence_threshold),
        cooldown_sec=w.cooldown_sec,
        notify_email=w.notify_email,
        notify_sms=w.notify_sms,
        notify_push=w.notify_push,
        notify_in_app=w.notify_in_app,
        notify_telegram=w.notify_telegram,
        checks_run=w.checks_run,
        consecutive_errors=w.consecutive_errors,
        next_check_at=_ensure_utc(w.next_check_at) or datetime.now(timezone.utc),
        last_checked_at=_ensure_utc(w.last_checked_at),
        last_triggered_at=_ensure_utc(w.last_triggered_at),
        cooldown_until=_ensure_utc(w.cooldown_until),
        expires_at=_ensure_utc(w.expires_at) or datetime.now(timezone.utc),
        created_at=_ensure_utc(w.created_at) or datetime.now(timezone.utc),
        updated_at=_ensure_utc(w.updated_at) or datetime.now(timezone.utc),
    )


def _serialize_run(r: WatchCheckRun) -> CheckRunResponse:
    sources: list[AuditedSource] = []
    if r.sources_json:
        try:
            raw_list = json.loads(r.sources_json)
            if isinstance(raw_list, list):
                for row in raw_list:
                    if isinstance(row, dict) and row.get("url"):
                        sources.append(
                            AuditedSource(
                                title=str(row.get("title") or row.get("url")),
                                url=str(row["url"]),
                                snippet=str(row.get("snippet") or ""),
                                published_at=(
                                    str(row["published_at"]) if row.get("published_at") else None
                                ),
                            )
                        )
        except (json.JSONDecodeError, ValueError):
            pass

    return CheckRunResponse(
        id=r.id,
        watch_id=r.watch_id,
        outcome=r.outcome,
        sources_fetched=r.sources_fetched,
        new_sources_count=r.new_sources_count,
        cache_hit=r.cache_hit,
        llm_invoked=r.llm_invoked,
        confidence=float(r.confidence) if r.confidence is not None else None,
        note=r.note,
        provider_name=r.provider_name,
        sources=sources,
        duration_ms=r.duration_ms,
        checked_at=_ensure_utc(r.checked_at) or datetime.now(timezone.utc),
    )


def _enforce_notify_channels(
    *,
    user: User,
    notify_email: bool,
    notify_sms: bool,
    notify_telegram: bool,
) -> tuple[bool, bool, bool]:
    # Gracefully disable email if user has no email (e.g. Phone-only account)
    # when not explicitly possible, and raise clear 400 for SMS/Telegram without contact
    effective_email = notify_email and bool(user.email and user.email.strip())
    if notify_sms and not (user.phone_number and user.phone_number.strip()):
        raise AppError(
            status=400,
            title="Phone Required for SMS Alerts",
            detail="Verify your phone number in Profile before enabling SMS alerts.",
            error_type="https://watchbell.app/errors/channel-unavailable",
        )
    if notify_telegram and not (user.telegram_chat_id and user.telegram_chat_id.strip()):
        raise AppError(
            status=400,
            title="Telegram Not Connected",
            detail="Add your Telegram Chat ID in Settings before enabling Telegram alerts.",
            error_type="https://watchbell.app/errors/channel-unavailable",
        )
    return effective_email, notify_sms, notify_telegram


async def _get_owned_watch(
    db: AsyncSession, *, watch_id: uuid.UUID, user_id: uuid.UUID
) -> Watch:
    """Strictly scope watch queries to authenticated user_id (Edge Case #15: zero IDOR)."""
    stmt = select(Watch).where(Watch.id == watch_id, Watch.user_id == user_id)
    watch = (await db.execute(stmt)).scalar_one_or_none()
    if watch is None:
        raise AppError(
            status=404,
            title="Watch Not Found",
            detail="No watch exists with that ID for your account.",
            error_type="https://watchbell.app/errors/watch-not-found",
        )
    return watch


@router.post("/parse", response_model=ParseWatchResponse)
async def parse_watch_prompt(
    body: ParseWatchRequest,
    current_user: User = Depends(get_current_user),
) -> ParseWatchResponse:
    ensure_quota_date(current_user)
    byok_llm_key = decrypt_secret(current_user.byok_llm_key_enc)
    llm = get_llm_provider(byok_key=byok_llm_key)
    now = datetime.now(timezone.utc)

    plan = await llm.parse_watch_prompt(
        prompt=body.prompt.strip(),
        user_timezone=current_user.timezone,
        now_utc=now,
    )

    if plan.needs_clarification:
        return ParseWatchResponse(
            needs_clarification=True,
            clarification_question=plan.clarification_question
            or "Could you be a bit more specific about what should trigger this alert?",
            clarification_suggestions=plan.clarification_suggestions[:3],
        )

    tier = effective_tier(current_user, plan.source_type)
    min_interval = 600 if (tier == "FREE" and plan.source_type != "WEB_SEARCH") else 300
    interval_sec = max(min_interval, plan.check_interval_sec)
    max_ttl = max_ttl_hours_for(interval_sec, tier=tier, source_type=plan.source_type)
    ttl_hours = max(1, min(plan.ttl_hours, max_ttl))

    is_free_source = plan.source_type in ("RSS_FEED", "DIRECT_URL")
    est_daily = estimate_daily_checks(interval_sec)
    if is_free_source:
        daily_limit = current_user.daily_direct_limit
        remaining = max(0, daily_limit - current_user.daily_direct_used)
        cost_label = f"Free source · ~{est_daily} of {daily_limit} daily URL/RSS checks"
    elif has_byok_search(current_user):
        daily_limit = 9999
        remaining = 9999
        cost_label = f"BYOK Search · ~{est_daily} checks/day (your API key)"
    else:
        daily_limit = current_user.daily_search_limit
        remaining = max(0, daily_limit - current_user.daily_search_used)
        cost_label = f"Uses ~{min(est_daily, daily_limit)} of {daily_limit} daily search checks"

    return ParseWatchResponse(
        needs_clarification=False,
        title=plan.title[:160] or body.prompt.strip()[:80],
        source_type=plan.source_type,
        search_query=plan.search_query,
        target_url=plan.target_url,
        condition_text=plan.condition_text or body.prompt.strip(),
        category=plan.category,
        mode=plan.mode,
        check_interval_sec=interval_sec,
        freshness_window_hrs=plan.freshness_window_hrs,
        ttl_hours=ttl_hours,
        max_ttl_hours=max_ttl,
        was_summarized=plan.was_summarized,
        summary_note=plan.summary_note,
        quota_estimate=QuotaEstimate(
            estimated_daily_checks=est_daily,
            daily_limit=daily_limit,
            remaining_today=remaining,
            is_free_source=is_free_source,
            cost_label=cost_label,
        ),
    )


@router.post("", response_model=WatchResponse, status_code=201)
async def create_watch(
    body: CreateWatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchResponse:
    # SSRF validation on RSS_FEED / DIRECT_URL creation (Edge Case #7)
    clean_url: str | None = None
    if body.source_type in ("RSS_FEED", "DIRECT_URL") and body.target_url:
        clean_url = await validate_url_ssrf(body.target_url)

    active_stmt = (
        select(func.count())
        .select_from(Watch)
        .where(Watch.user_id == current_user.id, Watch.status == "ACTIVE")
    )
    active_count = int((await db.execute(active_stmt)).scalar_one() or 0)

    burst_stmt = (
        select(func.count())
        .select_from(Watch)
        .where(
            Watch.user_id == current_user.id,
            Watch.status == "ACTIVE",
            Watch.source_type == "WEB_SEARCH",
            Watch.check_interval_sec < 900,
        )
    )
    burst_count = int((await db.execute(burst_stmt)).scalar_one() or 0)

    expires_at = enforce_watch_creation_rules(
        user=current_user,
        source_type=body.source_type,
        check_interval_sec=body.check_interval_sec,
        ttl_hours=body.ttl_hours,
        active_count=active_count,
        active_burst_search_count=burst_count,
    )

    eff_email, eff_sms, eff_tg = _enforce_notify_channels(
        user=current_user,
        notify_email=body.notify_email,
        notify_sms=body.notify_sms,
        notify_telegram=body.notify_telegram,
    )

    now = datetime.now(timezone.utc)
    watch = Watch(
        user_id=current_user.id,
        title=body.title.strip(),
        user_prompt=body.user_prompt.strip(),
        source_type=body.source_type,
        search_query=body.search_query.strip() if body.search_query else None,
        target_url=clean_url,
        condition_text=body.condition_text.strip(),
        category=body.category,
        status="ACTIVE",
        mode=body.mode,
        check_interval_sec=body.check_interval_sec,
        freshness_window_hrs=body.freshness_window_hrs,
        confidence_threshold=Decimal(f"{body.confidence_threshold:.2f}"),
        cooldown_sec=body.cooldown_sec,
        notify_email=eff_email,
        notify_sms=eff_sms,
        notify_push=body.notify_push,
        notify_in_app=body.notify_in_app,
        notify_telegram=eff_tg,
        next_check_at=now + timedelta(seconds=body.check_interval_sec),
        expires_at=expires_at,
    )
    db.add(watch)
    await db.commit()
    await db.refresh(watch)

    if body.run_initial_check:
        await execute_watch_check(db, watch_id=watch.id, ignore_cooldown=True)
        await db.refresh(watch)

    return _serialize_watch(watch)


@router.get("", response_model=WatchListResponse)
async def list_watches(
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchListResponse:
    # Compute accurate per-status counts for this user so filter pills never lie
    counts_stmt = (
        select(Watch.status, func.count())
        .where(Watch.user_id == current_user.id)
        .group_by(Watch.status)
    )
    status_counts: dict[str, int] = {st: 0 for st in VALID_STATUSES}
    total_all = 0
    for st_val, cnt in (await db.execute(counts_stmt)).all():
        status_counts[str(st_val)] = int(cnt)
        total_all += int(cnt)
    status_counts["ALL"] = total_all

    stmt = (
        select(Watch)
        .where(Watch.user_id == current_user.id)
        .order_by(Watch.created_at.desc())
    )
    if status and status.strip():
        st_upper = status.strip().upper()
        if st_upper != "ALL":
            if st_upper not in VALID_STATUSES:
                raise AppError(
                    status=400,
                    title="Invalid Status Filter",
                    detail=f"Unknown watch status filter: '{status}'.",
                )
            stmt = stmt.where(Watch.status == st_upper)
    if category and category.strip():
        cat_upper = category.strip().upper()
        if cat_upper != "ALL":
            if cat_upper not in VALID_CATEGORIES:
                raise AppError(
                    status=400,
                    title="Invalid Category Filter",
                    detail=f"Unknown category filter: '{category}'.",
                )
            stmt = stmt.where(Watch.category == cat_upper)

    rows = (await db.execute(stmt)).scalars().all()
    return WatchListResponse(
        server_now=datetime.now(timezone.utc),
        status_counts=status_counts,
        items=[_serialize_watch(w) for w in rows],
    )


@router.get("/{watch_id}", response_model=WatchDetailResponse)
async def get_watch_detail(
    watch_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchDetailResponse:
    watch = await _get_owned_watch(db, watch_id=watch_id, user_id=current_user.id)

    total_stmt = (
        select(func.count())
        .select_from(WatchCheckRun)
        .where(WatchCheckRun.watch_id == watch.id)
    )
    total = int((await db.execute(total_stmt)).scalar_one() or 0)

    runs_stmt = (
        select(WatchCheckRun)
        .where(WatchCheckRun.watch_id == watch.id)
        .order_by(WatchCheckRun.checked_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    runs = (await db.execute(runs_stmt)).scalars().all()

    return WatchDetailResponse(
        server_now=datetime.now(timezone.utc),
        watch=_serialize_watch(watch),
        runs=[_serialize_run(r) for r in runs],
        runs_total=total,
        runs_page=page,
        runs_page_size=page_size,
    )


@router.patch("/{watch_id}", response_model=WatchResponse)
async def update_watch(
    watch_id: uuid.UUID,
    body: UpdateWatchRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchResponse:
    watch = await _get_owned_watch(db, watch_id=watch_id, user_id=current_user.id)

    if body.title is not None:
        watch.title = body.title.strip()
    if body.condition_text is not None:
        watch.condition_text = body.condition_text.strip()
    if body.mode is not None:
        watch.mode = body.mode
    if body.check_interval_sec is not None:
        tier = effective_tier(current_user, watch.source_type)
        min_sec = 60 if tier == "BYOK" else (120 if tier == "PRO" else (300 if watch.source_type == "WEB_SEARCH" else 600))
        if body.check_interval_sec < min_sec:
            raise AppError(
                status=400,
                title="Interval Too Short",
                detail=f"Minimum check interval is {min_sec // 60} minute(s) on your plan.",
                error_type="https://watchbell.app/errors/interval-limit",
            )
        watch.check_interval_sec = body.check_interval_sec
        watch.next_check_at = datetime.now(timezone.utc) + timedelta(
            seconds=body.check_interval_sec
        )
    if body.freshness_window_hrs is not None:
        watch.freshness_window_hrs = body.freshness_window_hrs
    if body.confidence_threshold is not None:
        watch.confidence_threshold = Decimal(f"{body.confidence_threshold:.2f}")
    if body.cooldown_sec is not None:
        watch.cooldown_sec = body.cooldown_sec
    if body.notify_email is not None:
        if body.notify_email and not (current_user.email and current_user.email.strip()):
            raise AppError(
                status=400,
                title="Email Required",
                detail="Add an email address in Profile before enabling email alerts.",
            )
        watch.notify_email = body.notify_email
    if body.notify_sms is not None:
        if body.notify_sms and not (current_user.phone_number and current_user.phone_number.strip()):
            raise AppError(
                status=400,
                title="Phone Required",
                detail="Verify your phone number in Profile before enabling SMS alerts.",
            )
        watch.notify_sms = body.notify_sms
    if body.notify_push is not None:
        watch.notify_push = body.notify_push
    if body.notify_in_app is not None:
        watch.notify_in_app = body.notify_in_app
    if body.notify_telegram is not None:
        if body.notify_telegram and not (
            current_user.telegram_chat_id and current_user.telegram_chat_id.strip()
        ):
            raise AppError(
                status=400,
                title="Telegram Not Connected",
                detail="Add your Telegram Chat ID in Settings before enabling Telegram alerts.",
            )
        watch.notify_telegram = body.notify_telegram
    if body.status is not None:
        watch.status = body.status
        if body.status == "ACTIVE":
            watch.consecutive_errors = 0
            watch.next_check_at = datetime.now(timezone.utc) + timedelta(
                seconds=watch.check_interval_sec
            )

    await db.commit()
    await db.refresh(watch)
    return _serialize_watch(watch)


@router.post("/{watch_id}/check-now", response_model=CheckRunResponse)
async def check_watch_now(
    watch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CheckRunResponse:
    watch = await _get_owned_watch(db, watch_id=watch_id, user_id=current_user.id)
    if watch.status != "ACTIVE":
        raise AppError(
            status=400,
            title="Watch Not Active",
            detail=f"Cannot run manual check on a watch in status '{watch.status}'.",
            error_type="https://watchbell.app/errors/watch-not-active",
        )

    cooldown_sec = 30 if (current_user.plan_tier == "PRO" or has_byok_search(current_user)) else 300
    try:
        redis = get_redis()
    except Exception:
        redis = None
    await enforce_rate_limit(
        redis,
        key=f"rl:check-now:{current_user.id}:{watch.id}",
        limit=1,
        window_sec=cooldown_sec,
        detail=f"Manual check cooldown active. Please wait {cooldown_sec} seconds.",
    )

    run = await execute_watch_check(db, watch_id=watch.id, ignore_cooldown=True)
    if run is None:
        raise AppError(
            status=400,
            title="Check Skipped",
            detail="Watch check could not be executed.",
        )
    return _serialize_run(run)


@router.post("/{watch_id}/keep-watching", response_model=WatchResponse)
async def keep_watching(
    watch_id: uuid.UUID,
    body: KeepWatchingRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> WatchResponse:
    """Re-arm a triggered watch as RECURRING while preserving watch_seen_sources hashes."""
    watch = await _get_owned_watch(db, watch_id=watch_id, user_id=current_user.id)
    req = body or KeepWatchingRequest()
    tier = effective_tier(current_user, watch.source_type)
    interval = req.check_interval_sec or watch.check_interval_sec
    max_ttl = max_ttl_hours_for(interval, tier=tier, source_type=watch.source_type)
    clamped_ttl = max(1, min(req.ttl_hours, max_ttl))
    now = datetime.now(timezone.utc)

    watch.mode = "RECURRING"
    watch.status = "ACTIVE"
    watch.check_interval_sec = interval
    watch.consecutive_errors = 0
    watch.cooldown_until = now + timedelta(seconds=watch.cooldown_sec)
    watch.next_check_at = now + timedelta(seconds=interval)
    watch.expires_at = now + timedelta(hours=clamped_ttl)

    await db.commit()
    await db.refresh(watch)
    return _serialize_watch(watch)


@router.delete("/{watch_id}", status_code=204)
async def delete_watch(
    watch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    watch = await _get_owned_watch(db, watch_id=watch_id, user_id=current_user.id)
    await db.delete(watch)
    await db.commit()
