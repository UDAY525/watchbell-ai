"""Core WatchBell Verification Pipeline (Section 6 + Section 8 Edge Cases).

Flow:
1. Pre-flight: ACTIVE, not expired, cooldown elapsed, user quota, global circuit breaker (<80%)
2. Fetch: RSS/URL conditional HTTP (ETag/304) OR WEB_SEARCH with shared Redis cache
3. Zero-LLM Fingerprint Gate: SHA-256 against watch_seen_sources
4. LLM Strict Judge: only on new items, current UTC + user local date, prompt-injection delimiters
5. Hard Server-Side Post-Guards:
   - confidence >= watch.confidence_threshold
   - is_stale_or_old_event == False
   - source_url exists verbatim (or canonical match) in fetched items list
   - evidence_quote has real substring/token overlap with matched item
6. Commit DB state FIRST -> ONLY POST-COMMIT send SSE, Resend HTTPS email, Web Push, Telegram
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.service import ensure_quota_date
from app.config import get_settings
from app.events.router import publish_user_event
from app.models import PushSubscription, User, Watch, WatchAlert, WatchCheckRun, WatchSeenSource
from app.providers.fetchers.rss import fetch_rss
from app.providers.fetchers.webpage import fetch_webpage
from app.providers.llm.base import JudgeVerdict
from app.providers.llm.factory import get_llm_provider
from app.providers.models import FetchResult, SourceItem, canonicalize_url, normalize_text
from app.providers.notify.resend_http import send_alert_email, send_error_email
from app.providers.notify.sms import send_alert_sms
from app.providers.notify.telegram import send_telegram_alert
from app.providers.notify.webpush import send_web_push
from app.providers.search.base import freshness_bucket
from app.providers.search.factory import get_search_provider
from app.redis_client import get_redis
from app.security.crypto import decrypt_secret, generate_opaque_token, sha256_hex
from app.security.ssrf import ResolverFn, default_resolve_host
from app.watches.quotas import (
    check_circuit_breaker,
    has_byok_search,
    increment_provider_usage,
    user_can_run_llm_check,
    user_can_run_source_check,
)

logger = logging.getLogger(__name__)

MAX_CONSECUTIVE_ERRORS = 5
MAX_BACKOFF_SEC = 6 * 3600  # 6 hours

CACHE_TTL_BY_CATEGORY = {
    "SPORTS": 120,     # 2 min
    "NEWS": 900,       # 15 min
    "MEETINGS": 600,   # 10 min
    "PRICE": 900,      # 15 min
    "EXAMS": 21600,    # 6 hours
    "GENERAL": 900,    # 15 min
}


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def search_cache_key(query: str, freshness_window_hrs: int) -> str:
    norm_q = normalize_text(query)
    bucket = freshness_bucket(freshness_window_hrs)
    digest = hashlib.sha256(f"{norm_q}|{bucket}".encode()).hexdigest()
    return f"search:cache:{digest}"


def compute_backoff_sec(base_interval_sec: int, consecutive_errors: int) -> int:
    multiplier = 2 ** max(0, consecutive_errors - 1)
    return min(MAX_BACKOFF_SEC, base_interval_sec * multiplier)


def serialize_sources_audit(items: list[SourceItem], limit: int = 5) -> str:
    payload = [
        {
            "title": item.title[:160],
            "url": item.url,
            "snippet": item.snippet[:260],
            "published_at": item.published_at.isoformat() if item.published_at else None,
        }
        for item in items[:limit]
    ]
    return json.dumps(payload)


def filter_fresh_items(
    items: list[SourceItem],
    *,
    freshness_window_hrs: int,
    now_utc: datetime,
) -> tuple[list[SourceItem], int]:
    """Server-side stale-article filter when providers supply published_at timestamps."""
    # Allow 25% grace window for timezone / indexing skew
    cutoff = now_utc - timedelta(hours=freshness_window_hrs * 1.25)
    fresh: list[SourceItem] = []
    dropped = 0
    for item in items:
        pub = _ensure_utc(item.published_at)
        if pub is not None and pub < cutoff:
            dropped += 1
            continue
        fresh.append(item)
    return fresh, dropped


def verify_verdict_against_sources(
    *,
    verdict: JudgeVerdict,
    fetched_items: list[SourceItem],
    confidence_threshold: float,
) -> tuple[bool, str | None]:
    """Hard server-side anti-hallucination guard (Edge Cases #1, #2, #13).

    Returns (is_valid_match, rejection_reason).
    """
    if not verdict.matched:
        return False, "LLM returned matched=false"

    if verdict.is_stale_or_old_event:
        return False, "Rejected stale or old event"

    if verdict.confidence < confidence_threshold:
        return (
            False,
            f"Confidence {verdict.confidence:.2f} below threshold {confidence_threshold:.2f}",
        )

    if not verdict.source_url or not verdict.source_url.strip():
        return False, "Missing source_url in LLM verdict"

    verdict_url_raw = verdict.source_url.strip()
    verdict_url_canon = canonicalize_url(verdict_url_raw)
    matched_item: SourceItem | None = None
    for item in fetched_items:
        if item.url.strip() == verdict_url_raw or item.canonical_url == verdict_url_canon:
            matched_item = item
            break

    if matched_item is None:
        return False, "Hallucinated source_url not present in fetched sources"

    quote = normalize_text(verdict.evidence_quote)
    if len(quote) < 8:
        return False, "Evidence quote missing or too short"

    haystack = normalize_text(f"{matched_item.title} {matched_item.snippet}")

    # Numeric consistency guard: any 2+ digit number inside evidence_quote must exist in source
    source_nums = set(re.findall(r"\d{2,}", haystack))
    quote_nums = set(re.findall(r"\d{2,}", quote))
    invented_nums = quote_nums - source_nums
    if invented_nums:
        return (
            False,
            f"Evidence quote contains unverified number(s): {', '.join(sorted(invented_nums))}",
        )

    if quote in haystack:
        return True, None

    # Fallback: require strong token overlap (>= 60%) for minor punctuation differences
    quote_tokens = [t for t in re.findall(r"[a-z0-9]+", quote) if len(t) >= 2]
    if not quote_tokens:
        return False, "Evidence quote contains no verifiable tokens"
    haystack_tokens = set(re.findall(r"[a-z0-9]+", haystack))
    overlap = sum(1 for t in quote_tokens if t in haystack_tokens) / len(quote_tokens)
    if overlap < 0.60:
        return (
            False,
            f"Evidence quote failed verification against source snippet (overlap={overlap:.2f})",
        )

    return True, None


async def _get_cached_search(cache_key: str) -> list[SourceItem] | None:
    try:
        redis = get_redis()
        raw = await redis.get(cache_key)
        if not raw:
            return None
        parsed = json.loads(raw)
        if not isinstance(parsed, list):
            return None
        return [SourceItem.from_cache_dict(row) for row in parsed]
    except Exception:
        return None


async def _set_cached_search(cache_key: str, items: list[SourceItem], ttl_sec: int) -> None:
    try:
        redis = get_redis()
        payload = json.dumps([item.to_cache_dict() for item in items])
        await redis.set(cache_key, payload, ex=ttl_sec)
    except Exception:
        pass


async def _fetch_sources(
    db: AsyncSession,
    *,
    watch: Watch,
    user: User,
    resolver: ResolverFn = default_resolve_host,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FetchResult:
    settings = get_settings()

    if watch.source_type == "RSS_FEED":
        return await fetch_rss(
            watch.target_url or "",
            etag=watch.last_etag,
            last_modified=watch.last_modified_hdr,
            resolver=resolver,
            transport=transport,
        )

    if watch.source_type == "DIRECT_URL":
        return await fetch_webpage(
            watch.target_url or "",
            etag=watch.last_etag,
            last_modified=watch.last_modified_hdr,
            resolver=resolver,
            transport=transport,
        )

    # WEB_SEARCH with shared Redis cache (Edge Case #5)
    query = (watch.search_query or watch.user_prompt).strip()
    cache_key = search_cache_key(query, watch.freshness_window_hrs)
    cached_items = await _get_cached_search(cache_key)
    if cached_items is not None:
        return FetchResult(items=cached_items, cache_hit=True, provider_name="redis-cache")

    byok_key = decrypt_secret(user.byok_search_key_enc)
    provider = get_search_provider(byok_key=byok_key)
    items = await provider.search(
        query=query,
        freshness_window_hrs=watch.freshness_window_hrs,
        max_results=8,
    )
    ttl_sec = CACHE_TTL_BY_CATEGORY.get(watch.category, 900)
    await _set_cached_search(cache_key, items, ttl_sec)

    # Track global usage for non-BYOK search calls (Edge Case #11)
    if not byok_key:
        await increment_provider_usage(
            db,
            provider_name=provider.name,
            monthly_limit=settings.search_monthly_limit,
        )

    return FetchResult(items=items, cache_hit=False, provider_name=provider.name)


async def execute_watch_check(
    db: AsyncSession,
    *,
    watch_id: uuid.UUID,
    ignore_cooldown: bool = False,
    resolver: ResolverFn = default_resolve_host,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WatchCheckRun | None:
    """Run one complete verification cycle for a watch.

    Commits DB state before emitting SSE/email/push notifications.
    """
    started = time.perf_counter()
    settings = get_settings()
    now = datetime.now(timezone.utc)

    watch = await db.get(Watch, watch_id)
    if watch is None:
        return None
    user = await db.get(User, watch.user_id)
    if user is None:
        return None

    def _finish_duration() -> int:
        return int((time.perf_counter() - started) * 1000)

    def _advance_next(seconds: int | None = None) -> None:
        step = seconds if seconds is not None else watch.check_interval_sec
        watch.next_check_at = now + timedelta(seconds=step)
        watch.last_checked_at = now
        watch.locked_until = None

    # Pre-flight: status check
    if watch.status != "ACTIVE":
        watch.locked_until = None
        await db.commit()
        return None

    # Pre-flight: TTL expiry (Edge Case #3)
    expires_at = _ensure_utc(watch.expires_at)
    if expires_at is not None and expires_at <= now:
        watch.status = "EXPIRED"
        watch.locked_until = None
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="QUOTA_SKIPPED",
            note="Watch reached its expiry TTL and was closed automatically.",
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        await publish_user_event(
            user.id,
            "watch.updated",
            {"watch_id": str(watch.id), "status": watch.status},
        )
        return run

    # Pre-flight: Cooldown check for RECURRING watches (Edge Case #6)
    cooldown_until = _ensure_utc(watch.cooldown_until)
    if not ignore_cooldown and cooldown_until is not None and cooldown_until > now:
        watch.next_check_at = cooldown_until
        watch.locked_until = None
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="QUOTA_SKIPPED",
            note="Skipped during post-alert cooldown window.",
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        return run

    ensure_quota_date(user)

    # Pre-flight: User source quota
    if not user_can_run_source_check(user, watch.source_type):
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="QUOTA_SKIPPED",
            note="Daily source check quota exhausted.",
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        _advance_next()
        db.add(run)
        await db.commit()
        return run

    # Pre-flight: Global provider circuit breaker for non-BYOK WEB_SEARCH (Edge Case #11)
    using_byok_search = has_byok_search(user)
    if watch.source_type == "WEB_SEARCH" and not using_byok_search:
        search_provider_name = get_search_provider().name
        allowed = await check_circuit_breaker(
            db,
            provider_name=search_provider_name,
            monthly_limit=settings.search_monthly_limit,
        )
        if not allowed:
            # Check if shared cache already has a hit before skipping!
            cache_key = search_cache_key(
                (watch.search_query or watch.user_prompt).strip(),
                watch.freshness_window_hrs,
            )
            if await _get_cached_search(cache_key) is None:
                run = WatchCheckRun(
                    watch_id=watch.id,
                    outcome="QUOTA_SKIPPED",
                    note=(
                        "Global search circuit breaker active (>=80% monthly quota). "
                        "Use RSS/DIRECT_URL or add your own BYOK key to continue."
                    ),
                    duration_ms=_finish_duration(),
                    checked_at=now,
                )
                _advance_next(max(watch.check_interval_sec, 3600))
                db.add(run)
                await db.commit()
                return run

    # Execute Fetch
    post_commit_error_email: str | None = None
    try:
        fetch_result = await _fetch_sources(
            db,
            watch=watch,
            user=user,
            resolver=resolver,
            transport=transport,
        )
    except Exception as exc:
        watch.consecutive_errors += 1
        watch.checks_run += 1
        err_msg = str(exc)[:400]
        if watch.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            watch.status = "ERROR"
            watch.locked_until = None
            watch.last_checked_at = now
            post_commit_error_email = err_msg
            note = f"Paused after {MAX_CONSECUTIVE_ERRORS} consecutive failures: {err_msg}"
        else:
            backoff = compute_backoff_sec(watch.check_interval_sec, watch.consecutive_errors)
            _advance_next(backoff)
            note = f"Error #{watch.consecutive_errors} (backoff {backoff}s): {err_msg}"

        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="ERROR",
            note=note,
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()

        if post_commit_error_email and watch.notify_email and user.email:
            await send_error_email(
                to_email=user.email,
                watch_title=watch.title,
                error_detail=post_commit_error_email,
            )
        await publish_user_event(
            user.id,
            "watch.checked",
            {"watch_id": str(watch.id), "outcome": "ERROR", "status": watch.status},
        )
        return run

    # Update conditional HTTP headers & counters on successful fetch
    watch.consecutive_errors = 0
    watch.checks_run += 1
    if fetch_result.etag:
        watch.last_etag = fetch_result.etag[:255]
    if fetch_result.last_modified:
        watch.last_modified_hdr = fetch_result.last_modified[:255]

    if watch.source_type == "WEB_SEARCH":
        if not fetch_result.cache_hit and not using_byok_search:
            user.daily_search_used += 1
    else:
        user.daily_direct_used += 1

    # Conditional 304 Not Modified -> skip LLM ($0!) (Edge Case #4)
    if fetch_result.not_modified:
        _advance_next()
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="NO_CHANGE",
            sources_fetched=0,
            new_sources_count=0,
            cache_hit=False,
            llm_invoked=False,
            note="HTTP 304 Not Modified (LLM skipped, $0)",
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        await publish_user_event(
            user.id,
            "watch.checked",
            {"watch_id": str(watch.id), "outcome": "NO_CHANGE"},
        )
        return run

    items = fetch_result.items
    # Server-side stale timestamp filter when providers include published_at
    fresh_items, stale_dropped = filter_fresh_items(
        items,
        freshness_window_hrs=watch.freshness_window_hrs,
        now_utc=now,
    )
    items = fresh_items
    audited_json = serialize_sources_audit(items)
    if not items:
        _advance_next()
        note = (
            f"Dropped {stale_dropped} stale result(s) outside {watch.freshness_window_hrs}h window."
            if stale_dropped
            else "No matching source items returned."
        )
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="NO_RESULTS",
            sources_fetched=0,
            new_sources_count=0,
            cache_hit=fetch_result.cache_hit,
            llm_invoked=False,
            note=note,
            provider_name=fetch_result.provider_name,
            sources_json=audited_json,
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        return run

    # Zero-LLM Fingerprint Dedup Gate (Edge Cases #4 & #6)
    item_hashes = [(item, item.fingerprint()) for item in items]
    candidate_hashes = [h for _, h in item_hashes]
    existing_stmt = select(WatchSeenSource.content_hash).where(
        WatchSeenSource.watch_id == watch.id,
        WatchSeenSource.content_hash.in_(candidate_hashes),
    )
    existing_hashes = set((await db.execute(existing_stmt)).scalars().all())
    new_pairs = [(item, h) for item, h in item_hashes if h not in existing_hashes]

    if not new_pairs:
        _advance_next()
        outcome = "CACHE_HIT" if fetch_result.cache_hit else "NO_CHANGE"
        note = (
            f"Fetched {len(items)} cached results · Unchanged (LLM skipped, $0)"
            if fetch_result.cache_hit
            else f"Fetched {len(items)} results · Unchanged (LLM skipped, $0)"
        )
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome=outcome,
            sources_fetched=len(items),
            new_sources_count=0,
            cache_hit=fetch_result.cache_hit,
            llm_invoked=False,
            note=note,
            provider_name=fetch_result.provider_name,
            sources_json=audited_json,
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        await publish_user_event(
            user.id,
            "watch.checked",
            {"watch_id": str(watch.id), "outcome": outcome},
        )
        return run

    # Record seen fingerprints immediately to prevent re-evaluating unchanged items later
    seen_added: set[str] = set()
    for item, h in new_pairs:
        if h in seen_added:
            continue
        seen_added.add(h)
        db.add(
            WatchSeenSource(
                watch_id=watch.id,
                content_hash=h,
                source_url=item.url,
                first_seen_at=now,
            )
        )

    # Check user LLM quota before calling LLM judge
    if not user_can_run_llm_check(user):
        _advance_next()
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="QUOTA_SKIPPED",
            sources_fetched=len(items),
            new_sources_count=len(new_pairs),
            cache_hit=fetch_result.cache_hit,
            llm_invoked=False,
            note="Daily LLM judge quota exhausted.",
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        return run

    # Invoke LLM strict judge on new items ONLY
    byok_llm_key = decrypt_secret(user.byok_llm_key_enc)
    llm = get_llm_provider(byok_key=byok_llm_key)
    new_items = [item for item, _ in new_pairs]

    try:
        verdict = await llm.judge_sources(
            condition_text=watch.condition_text,
            user_prompt=watch.user_prompt,
            freshness_window_hrs=watch.freshness_window_hrs,
            user_timezone=user.timezone,
            now_utc=now,
            items=new_items,
        )
    except Exception as exc:
        watch.consecutive_errors += 1
        err_msg = str(exc)[:400]
        if watch.consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
            watch.status = "ERROR"
            watch.locked_until = None
            watch.last_checked_at = now
            post_commit_error_email = err_msg
            note = f"Paused after {MAX_CONSECUTIVE_ERRORS} consecutive LLM failures: {err_msg}"
        else:
            backoff = compute_backoff_sec(watch.check_interval_sec, watch.consecutive_errors)
            _advance_next(backoff)
            note = f"LLM error #{watch.consecutive_errors} (backoff {backoff}s): {err_msg}"

        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="ERROR",
            sources_fetched=len(items),
            new_sources_count=len(new_pairs),
            cache_hit=fetch_result.cache_hit,
            llm_invoked=True,
            note=note,
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        if post_commit_error_email and watch.notify_email and user.email:
            await send_error_email(
                to_email=user.email,
                watch_title=watch.title,
                error_detail=post_commit_error_email,
            )
        return run

    if not byok_llm_key:
        user.daily_llm_used += 1
        await increment_provider_usage(
            db,
            provider_name=llm.name,
            monthly_limit=settings.llm_monthly_limit,
        )

    # Hard Server-Side Anti-Hallucination Post-Guards (Edge Cases #1, #2, #13)
    threshold = float(watch.confidence_threshold)
    is_valid_match, reject_reason = verify_verdict_against_sources(
        verdict=verdict,
        fetched_items=new_items,
        confidence_threshold=threshold,
    )

    if not is_valid_match:
        _advance_next()
        run = WatchCheckRun(
            watch_id=watch.id,
            outcome="NO_MATCH",
            sources_fetched=len(items),
            new_sources_count=len(new_pairs),
            cache_hit=fetch_result.cache_hit,
            llm_invoked=True,
            confidence=Decimal(f"{verdict.confidence:.2f}"),
            note=f"Checked {len(new_pairs)} new item(s) · {reject_reason}",
            provider_name=fetch_result.provider_name,
            sources_json=audited_json,
            duration_ms=_finish_duration(),
            checked_at=now,
        )
        db.add(run)
        await db.commit()
        await publish_user_event(
            user.id,
            "watch.checked",
            {"watch_id": str(watch.id), "outcome": "NO_MATCH"},
        )
        return run

    # Verified Match! Build Alert + single-use Keep Watching token
    watch_closed = watch.mode == "ONE_SHOT"
    if watch_closed:
        watch.status = "TRIGGERED"
        watch.locked_until = None
        watch.last_checked_at = now
    else:
        watch.cooldown_until = now + timedelta(seconds=watch.cooldown_sec)
        _advance_next(max(watch.check_interval_sec, watch.cooldown_sec))
    watch.last_triggered_at = now

    raw_action_token = generate_opaque_token(24)
    alert = WatchAlert(
        watch_id=watch.id,
        user_id=user.id,
        headline=(verdict.headline or watch.title)[:240],
        summary=verdict.summary or verdict.evidence_quote,
        evidence_quote=verdict.evidence_quote,
        source_url=verdict.source_url,
        confidence=Decimal(f"{verdict.confidence:.2f}"),
        watch_closed=watch_closed,
        action_token_hash=sha256_hex(raw_action_token),
        action_expires_at=now + timedelta(hours=settings.action_token_expire_hours),
        triggered_at=now,
    )
    run = WatchCheckRun(
        watch_id=watch.id,
        outcome="MATCHED",
        sources_fetched=len(items),
        new_sources_count=len(new_pairs),
        cache_hit=fetch_result.cache_hit,
        llm_invoked=True,
        confidence=Decimal(f"{verdict.confidence:.2f}"),
        note=f"Verified match ({int(round(verdict.confidence * 100))}%)",
        provider_name=fetch_result.provider_name,
        sources_json=audited_json,
        duration_ms=_finish_duration(),
        checked_at=now,
    )
    db.add(alert)
    db.add(run)

    # Track email quota before commit if we plan to send (skip if user has no email!)
    should_send_email = (
        watch.notify_email
        and bool(user.email)
        and user.daily_email_used < user.daily_email_limit
    )
    if should_send_email:
        user.daily_email_used += 1
        await increment_provider_usage(
            db,
            provider_name="resend",
            monthly_limit=settings.email_monthly_limit,
        )

    # Fetch push subs before committing so we don't query after notifications
    push_subs: list[PushSubscription] = []
    if watch.notify_push:
        sub_res = await db.execute(
            select(PushSubscription).where(PushSubscription.user_id == user.id)
        )
        push_subs = list(sub_res.scalars().all())

    # COMMIT FIRST — Notifications ONLY fire post-commit!
    await db.commit()
    await db.refresh(alert)

    # --- POST-COMMIT NOTIFICATIONS ---
    base_api = settings.api_base_url.rstrip("/")
    keep_url = f"{base_api}/api/v1/alerts/action/{raw_action_token}?{urlencode({'action': 'keep'})}"
    dismiss_url = (
        f"{base_api}/api/v1/alerts/action/{raw_action_token}?{urlencode({'action': 'dismiss'})}"
    )

    if watch.notify_in_app:
        await publish_user_event(
            user.id,
            "alert.created",
            {
                "alert_id": str(alert.id),
                "watch_id": str(watch.id),
                "watch_status": watch.status,
                "headline": alert.headline,
                "summary": alert.summary,
                "confidence": float(alert.confidence),
                "source_url": alert.source_url,
            },
        )

    if should_send_email and user.email:
        await send_alert_email(
            to_email=user.email,
            watch_title=watch.title,
            headline=alert.headline,
            summary=alert.summary,
            evidence_quote=alert.evidence_quote,
            source_url=alert.source_url,
            confidence=float(alert.confidence),
            watch_closed=watch_closed,
            keep_url=keep_url,
            dismiss_url=dismiss_url,
        )

    if watch.notify_sms and user.phone_number:
        await send_alert_sms(
            to_phone=user.phone_number,
            headline=alert.headline,
            source_url=alert.source_url,
        )

    if push_subs:
        push_payload = {
            "title": f"WatchBell · {int(round(float(alert.confidence) * 100))}% Match",
            "body": alert.headline,
            "url": f"{settings.app_base_url.rstrip('/')}/alerts",
        }
        for sub in push_subs:
            await send_web_push(
                endpoint=sub.endpoint,
                p256dh_key=sub.p256dh_key,
                auth_key=sub.auth_key,
                payload=push_payload,
            )

    if watch.notify_telegram and user.telegram_chat_id:
        await send_telegram_alert(
            chat_id=user.telegram_chat_id,
            headline=alert.headline,
            summary=alert.summary,
            evidence_quote=alert.evidence_quote,
            source_url=alert.source_url,
            confidence=float(alert.confidence),
        )

    return run
