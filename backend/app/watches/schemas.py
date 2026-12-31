"""Pydantic schemas for watch creation, parsing, listing, and audit runs."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SourceType = Literal["WEB_SEARCH", "RSS_FEED", "DIRECT_URL"]
WatchStatus = Literal["ACTIVE", "PAUSED", "TRIGGERED", "EXPIRED", "ARCHIVED", "ERROR"]
WatchMode = Literal["ONE_SHOT", "RECURRING"]
CategoryType = Literal["SPORTS", "EXAMS", "NEWS", "MEETINGS", "PRICE", "GENERAL"]


class ParseWatchRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=2000)


class QuotaEstimate(BaseModel):
    estimated_daily_checks: int
    daily_limit: int
    remaining_today: int
    is_free_source: bool
    cost_label: str


class ParseWatchResponse(BaseModel):
    needs_clarification: bool
    clarification_question: str | None = None
    clarification_suggestions: list[str] = Field(default_factory=list)
    title: str = ""
    source_type: SourceType = "WEB_SEARCH"
    search_query: str | None = None
    target_url: str | None = None
    condition_text: str = ""
    category: CategoryType = "GENERAL"
    mode: WatchMode = "ONE_SHOT"
    check_interval_sec: int = 900
    freshness_window_hrs: int = 24
    ttl_hours: int = 24
    max_ttl_hours: int = 168
    was_summarized: bool = False
    summary_note: str | None = None
    quota_estimate: QuotaEstimate | None = None


class CreateWatchRequest(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    user_prompt: str = Field(min_length=2, max_length=2000)
    source_type: SourceType = "WEB_SEARCH"
    search_query: str | None = Field(default=None, max_length=300)
    target_url: str | None = Field(default=None, max_length=2000)
    condition_text: str = Field(min_length=3, max_length=1000)
    category: CategoryType = "GENERAL"
    mode: WatchMode = "ONE_SHOT"
    check_interval_sec: int = Field(default=900, ge=60, le=604800)
    freshness_window_hrs: int = Field(default=24, ge=1, le=720)
    confidence_threshold: float = Field(default=0.80, ge=0.50, le=0.99)
    cooldown_sec: int = Field(default=3600, ge=60, le=604800)
    ttl_hours: int = Field(default=24, ge=1, le=8760)
    notify_email: bool = True
    notify_sms: bool = False
    notify_push: bool = True
    notify_in_app: bool = True
    notify_telegram: bool = False
    run_initial_check: bool = False

    @model_validator(mode="after")
    def _validate_source_fields(self) -> CreateWatchRequest:
        if self.source_type == "WEB_SEARCH":
            if not (self.search_query and self.search_query.strip()):
                raise ValueError("search_query is required when source_type is WEB_SEARCH.")
        else:
            if not (self.target_url and self.target_url.strip()):
                raise ValueError(
                    "target_url is required when source_type is RSS_FEED or DIRECT_URL."
                )
        return self


class UpdateWatchRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=160)
    condition_text: str | None = Field(default=None, min_length=3, max_length=1000)
    mode: WatchMode | None = None
    status: Literal["ACTIVE", "PAUSED", "ARCHIVED"] | None = None
    check_interval_sec: int | None = Field(default=None, ge=60, le=604800)
    freshness_window_hrs: int | None = Field(default=None, ge=1, le=720)
    confidence_threshold: float | None = Field(default=None, ge=0.50, le=0.99)
    cooldown_sec: int | None = Field(default=None, ge=60, le=604800)
    notify_email: bool | None = None
    notify_sms: bool | None = None
    notify_push: bool | None = None
    notify_in_app: bool | None = None
    notify_telegram: bool | None = None


class KeepWatchingRequest(BaseModel):
    ttl_hours: int = Field(default=168, ge=1, le=8760)
    check_interval_sec: int | None = Field(default=None, ge=60, le=604800)


class WatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    user_prompt: str
    source_type: SourceType
    search_query: str | None
    target_url: str | None
    condition_text: str
    category: CategoryType
    status: WatchStatus
    mode: WatchMode
    check_interval_sec: int
    freshness_window_hrs: int
    confidence_threshold: float
    cooldown_sec: int
    notify_email: bool
    notify_sms: bool = False
    notify_push: bool
    notify_in_app: bool
    notify_telegram: bool
    checks_run: int
    consecutive_errors: int
    next_check_at: datetime
    last_checked_at: datetime | None
    last_triggered_at: datetime | None
    cooldown_until: datetime | None
    expires_at: datetime
    created_at: datetime
    updated_at: datetime


class WatchListResponse(BaseModel):
    server_now: datetime
    status_counts: dict[str, int] = Field(default_factory=dict)
    items: list[WatchResponse]


class AuditedSource(BaseModel):
    title: str
    url: str
    snippet: str = ""
    published_at: str | None = None


class CheckRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    watch_id: uuid.UUID
    outcome: str
    sources_fetched: int
    new_sources_count: int
    cache_hit: bool
    llm_invoked: bool
    confidence: float | None
    note: str | None
    provider_name: str | None = None
    sources: list[AuditedSource] = Field(default_factory=list)
    duration_ms: int
    checked_at: datetime


class WatchDetailResponse(BaseModel):
    server_now: datetime
    watch: WatchResponse
    runs: list[CheckRunResponse]
    runs_total: int
    runs_page: int
    runs_page_size: int
