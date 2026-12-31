"""SQLAlchemy 2.0 ORM models matching Alembic migration 0001_init_schema."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    column,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def today_utc() -> date:
    return datetime.now(timezone.utc).date()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("plan_tier IN ('FREE', 'PRO')", name="chk_plan_tier"),
        CheckConstraint("auth_provider IN ('PHONE', 'GOOGLE', 'EMAIL')", name="chk_auth_provider"),
        Index(
            "uq_users_email_lower",
            func.lower(column("email")),
            unique=True,
            sqlite_where=column("email").is_not(None),
            postgresql_where=column("email").is_not(None),
        ),
        Index(
            "uq_users_phone",
            column("phone_number"),
            unique=True,
            sqlite_where=column("phone_number").is_not(None),
            postgresql_where=column("phone_number").is_not(None),
        ),
        Index(
            "uq_users_google_sub",
            column("google_sub"),
            unique=True,
            sqlite_where=column("google_sub").is_not(None),
            postgresql_where=column("google_sub").is_not(None),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    phone_number: Mapped[str | None] = mapped_column(String(20), nullable=True)
    phone_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    auth_provider: Mapped[str] = mapped_column(String(20), nullable=False, default="GOOGLE")
    google_sub: Mapped[str | None] = mapped_column(String(128), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    profile_prompt_dismissed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="UTC")
    plan_tier: Mapped[str] = mapped_column(String(20), nullable=False, default="FREE")
    daily_search_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_search_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    daily_direct_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_direct_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    daily_llm_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_llm_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    daily_email_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_email_limit: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    quota_reset_date: Mapped[date] = mapped_column(Date, nullable=False, default=today_utc)
    byok_search_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    byok_llm_key_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"
    __table_args__ = (
        CheckConstraint("purpose IN ('LOGIN', 'LINK')", name="chk_otp_purpose"),
        Index("idx_otp_phone_created", "phone_number", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    phone_number: Mapped[str] = mapped_column(String(20), nullable=False)
    code_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    purpose: Mapped[str] = mapped_column(String(16), nullable=False, default="LOGIN")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    __table_args__ = (Index("idx_refresh_family", "family_id"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    family_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class Watch(Base):
    __tablename__ = "watches"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('WEB_SEARCH','RSS_FEED','DIRECT_URL')", name="chk_source_type"
        ),
        CheckConstraint(
            "status IN ('ACTIVE','PAUSED','TRIGGERED','EXPIRED','ARCHIVED','ERROR')",
            name="chk_status",
        ),
        CheckConstraint("mode IN ('ONE_SHOT','RECURRING')", name="chk_mode"),
        CheckConstraint(
            "category IN ('SPORTS','EXAMS','NEWS','MEETINGS','PRICE','GENERAL')",
            name="chk_category",
        ),
        CheckConstraint("check_interval_sec BETWEEN 60 AND 604800", name="chk_interval"),
        CheckConstraint("confidence_threshold BETWEEN 0.50 AND 0.99", name="chk_conf"),
        Index("idx_watches_user", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    user_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="WEB_SEARCH")
    search_query: Mapped[str | None] = mapped_column(String(300), nullable=True)
    target_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    condition_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="GENERAL")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    mode: Mapped[str] = mapped_column(String(20), nullable=False, default="ONE_SHOT")
    check_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False)
    freshness_window_hrs: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    confidence_threshold: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0.80")
    )
    cooldown_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=3600)
    notify_email: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_sms: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notify_push: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_in_app: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    notify_telegram: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_etag: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_modified_hdr: Mapped[str | None] = mapped_column(String(255), nullable=True)
    checks_run: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    consecutive_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class WatchSeenSource(Base):
    __tablename__ = "watch_seen_sources"

    watch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("watches.id", ondelete="CASCADE"),
        primary_key=True,
    )
    content_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class WatchCheckRun(Base):
    __tablename__ = "watch_check_runs"
    __table_args__ = (
        CheckConstraint(
            "outcome IN ('NO_RESULTS','NO_CHANGE','NO_MATCH','MATCHED','CACHE_HIT','ERROR','QUOTA_SKIPPED')",
            name="chk_outcome",
        ),
        Index("idx_runs_watch", "watch_id", "checked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    watch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("watches.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    sources_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_sources_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    llm_invoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider_name: Mapped[str | None] = mapped_column(String(48), nullable=True)
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class WatchAlert(Base):
    __tablename__ = "watch_alerts"
    __table_args__ = (
        CheckConstraint(
            "user_action IS NULL OR user_action IN ('KEEP_WATCHING','DISMISSED')",
            name="chk_user_action",
        ),
        Index("idx_alerts_user", "user_id", "triggered_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    watch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("watches.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    headline: Mapped[str] = mapped_column(String(240), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_quote: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(3, 2), nullable=False)
    watch_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    action_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    action_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    user_action: Mapped[str | None] = mapped_column(String(20), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    endpoint: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    p256dh_key: Mapped[str] = mapped_column(Text, nullable=False)
    auth_key: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )


class ProviderUsageMonthly(Base):
    __tablename__ = "provider_usage_monthly"

    month_key: Mapped[str] = mapped_column(String(7), primary_key=True)
    provider_name: Mapped[str] = mapped_column(String(32), primary_key=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    monthly_limit: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )
