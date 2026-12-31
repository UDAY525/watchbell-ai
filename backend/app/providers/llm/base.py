"""Abstract LLM provider interfaces and strict Pydantic verdict/plan schemas."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.providers.models import SourceItem

CategoryType = Literal["SPORTS", "EXAMS", "NEWS", "MEETINGS", "PRICE", "GENERAL"]
SourceType = Literal["WEB_SEARCH", "RSS_FEED", "DIRECT_URL"]
WatchMode = Literal["ONE_SHOT", "RECURRING"]


class JudgeVerdict(BaseModel):
    matched: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    headline: str = ""
    summary: str = ""
    evidence_quote: str = ""
    source_url: str = ""
    is_stale_or_old_event: bool = False


class ParsedWatchPlan(BaseModel):
    needs_clarification: bool = False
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
    was_summarized: bool = False
    summary_note: str | None = None


class LlmProviderError(RuntimeError):
    """Raised when the LLM provider returns an error or 429."""


class LlmProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def parse_watch_prompt(
        self,
        *,
        prompt: str,
        user_timezone: str,
        now_utc: datetime,
    ) -> ParsedWatchPlan:
        """Convert a natural-language sentence into an editable watch plan."""

    @abstractmethod
    async def judge_sources(
        self,
        *,
        condition_text: str,
        user_prompt: str,
        freshness_window_hrs: int,
        user_timezone: str,
        now_utc: datetime,
        items: list[SourceItem],
    ) -> JudgeVerdict:
        """Evaluate new source items strictly against condition_text."""
