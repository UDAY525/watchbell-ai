"""Abstract SearchProvider interface and freshness helpers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.providers.models import SourceItem


def freshness_bucket(freshness_window_hrs: int) -> str:
    if freshness_window_hrs <= 1:
        return "hour"
    if freshness_window_hrs <= 24:
        return "day"
    if freshness_window_hrs <= 168:
        return "week"
    return "month"


class SearchProviderError(RuntimeError):
    """Raised when an upstream search provider returns an error or 429."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class SearchProvider(ABC):
    name: str = "base"

    @abstractmethod
    async def search(
        self,
        *,
        query: str,
        freshness_window_hrs: int,
        max_results: int = 8,
    ) -> list[SourceItem]:
        """Execute a web search and return normalized source items."""
