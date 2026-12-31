"""Alerts inbox and signed single-use magic-link action handler (Edge Case #14)."""

from __future__ import annotations

import html
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.alerts.schemas import AlertListResponse, AlertResponse
from app.auth.router import get_current_user
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import User, Watch, WatchAlert
from app.security.crypto import sha256_hex
from app.watches.quotas import effective_tier, max_ttl_hours_for

router = APIRouter(prefix="/api/v1/alerts", tags=["alerts"])


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _serialize_alert(a: WatchAlert) -> AlertResponse:
    return AlertResponse(
        id=a.id,
        watch_id=a.watch_id,
        headline=a.headline,
        summary=a.summary,
        evidence_quote=a.evidence_quote,
        source_url=a.source_url,
        confidence=float(a.confidence),
        watch_closed=a.watch_closed,
        user_action=a.user_action,
        acknowledged_at=_ensure_utc(a.acknowledged_at),
        triggered_at=_ensure_utc(a.triggered_at) or datetime.now(timezone.utc),
    )


def _action_page_html(*, title: str, message: str, accent: str = "#38bdf8") -> HTMLResponse:
    settings = get_settings()
    app_url = settings.app_base_url.rstrip("/")
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>WatchBell — {html.escape(title)}</title>
</head>
<body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0f172a;color:#e2e8f0;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:24px;">
  <div style="max-width:440px;width:100%;background:#1e293b;border:1px solid #334155;border-radius:16px;padding:32px;text-align:center;">
    <div style="width:44px;height:44px;margin:0 auto 16px;border-radius:12px;background:{accent}22;color:{accent};display:flex;align-items:center;justify-content:center;font-size:20px;font-weight:700;">🔔</div>
    <h1 style="margin:0 0 10px;font-size:22px;color:#f8fafc;">{html.escape(title)}</h1>
    <p style="margin:0 0 24px;font-size:14px;line-height:1.6;color:#cbd5e1;">{html.escape(message)}</p>
    <a href="{html.escape(app_url, quote=True)}/alerts" style="display:inline-block;padding:10px 20px;background:{accent};color:#082f49;font-weight:700;font-size:14px;border-radius:8px;text-decoration:none;">
      Open WatchBell Dashboard
    </a>
  </div>
</body>
</html>"""
    return HTMLResponse(content=page, status_code=200)


@router.get("", response_model=AlertListResponse)
async def list_alerts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertListResponse:
    # Strictly filter by authenticated user_id (Edge Case #15)
    stmt = (
        select(WatchAlert)
        .where(WatchAlert.user_id == current_user.id)
        .order_by(WatchAlert.triggered_at.desc())
        .limit(100)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return AlertListResponse(
        server_now=datetime.now(timezone.utc),
        items=[_serialize_alert(a) for a in rows],
    )


@router.post("/{alert_id}/action", response_model=AlertResponse)
async def act_on_alert_in_app(
    alert_id: uuid.UUID,
    action: str = Query(pattern="^(keep|dismiss)$"),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertResponse:
    stmt = select(WatchAlert).where(
        WatchAlert.id == alert_id,
        WatchAlert.user_id == current_user.id,
    )
    alert = (await db.execute(stmt)).scalar_one_or_none()
    if alert is None:
        raise AppError(
            status=404,
            title="Alert Not Found",
            detail="No alert exists with that ID for your account.",
            error_type="https://watchbell.app/errors/alert-not-found",
        )

    now = datetime.now(timezone.utc)
    watch = await db.get(Watch, alert.watch_id)
    if action == "keep":
        alert.user_action = "KEEP_WATCHING"
        if watch is not None and watch.user_id == current_user.id:
            tier = effective_tier(current_user, watch.source_type)
            max_ttl = max_ttl_hours_for(
                watch.check_interval_sec, tier=tier, source_type=watch.source_type
            )
            watch.mode = "RECURRING"
            watch.status = "ACTIVE"
            watch.consecutive_errors = 0
            watch.cooldown_until = now + timedelta(seconds=watch.cooldown_sec)
            watch.next_check_at = now + timedelta(seconds=watch.check_interval_sec)
            watch.expires_at = now + timedelta(hours=min(168, max_ttl))
    else:
        alert.user_action = "DISMISSED"
        if watch is not None and watch.user_id == current_user.id and watch.status == "TRIGGERED":
            watch.status = "ARCHIVED"

    alert.acknowledged_at = now
    alert.action_token_hash = None
    await db.commit()
    await db.refresh(alert)
    return _serialize_alert(alert)


@router.get("/action/{token}", response_class=HTMLResponse)
async def handle_email_magic_action(
    token: str,
    action: str = Query(default="keep"),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """One-click email action handler (no login required, single-use hashed token).

    Edge Case #14: If clicked twice or expired, return a friendly 200 HTML page
    instead of a 500 error.
    """
    if action not in ("keep", "dismiss"):
        return _action_page_html(
            title="Invalid Action",
            message="The link action was not recognized. Please manage this watch in WatchBell.",
            accent="#f59e0b",
        )

    token_hash = sha256_hex(token)
    stmt = select(WatchAlert).where(WatchAlert.action_token_hash == token_hash)
    alert = (await db.execute(stmt)).scalar_one_or_none()

    if alert is None:
        return _action_page_html(
            title="Already Updated",
            message="This action link has already been used or is no longer valid.",
            accent="#94a3b8",
        )

    now = datetime.now(timezone.utc)
    expires = _ensure_utc(alert.action_expires_at)
    if expires is not None and expires <= now:
        alert.action_token_hash = None
        await db.commit()
        return _action_page_html(
            title="Link Expired",
            message="This one-click link has expired. You can re-arm or archive the watch from your dashboard.",
            accent="#f59e0b",
        )

    watch = await db.get(Watch, alert.watch_id)
    user = await db.get(User, alert.user_id)

    if action == "keep":
        alert.user_action = "KEEP_WATCHING"
        if watch is not None and user is not None:
            tier = effective_tier(user, watch.source_type)
            max_ttl = max_ttl_hours_for(
                watch.check_interval_sec, tier=tier, source_type=watch.source_type
            )
            watch.mode = "RECURRING"
            watch.status = "ACTIVE"
            watch.consecutive_errors = 0
            watch.cooldown_until = now + timedelta(seconds=watch.cooldown_sec)
            watch.next_check_at = now + timedelta(seconds=watch.check_interval_sec)
            watch.expires_at = now + timedelta(hours=min(168, max_ttl))
        title = "Keep Watching Enabled"
        message = (
            "Got it! Your watch is re-armed as recurring and will keep previous results "
            "remembered so you won't be alerted about the same event twice."
        )
        accent = "#38bdf8"
    else:
        alert.user_action = "DISMISSED"
        if watch is not None and watch.status == "TRIGGERED":
            watch.status = "ARCHIVED"
        title = "Watch Archived"
        message = "All set! This watch has been archived and will not send further alerts."
        accent = "#22c55e"

    alert.acknowledged_at = now
    alert.action_token_hash = None  # Single-use token invalidated immediately
    await db.commit()

    return _action_page_html(title=title, message=message, accent=accent)
