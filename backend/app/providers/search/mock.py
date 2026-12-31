"""Mock SearchProvider for local development and automated tests."""

from __future__ import annotations

from datetime import datetime, timezone

from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider


class MockSearchProvider(SearchProvider):
    name = "mock"

    def __init__(self, canned_results: list[SourceItem] | None = None) -> None:
        self._canned = canned_results
        self.call_count = 0
        self.last_query: str | None = None

    async def search(
        self,
        *,
        query: str,
        freshness_window_hrs: int,
        max_results: int = 8,
    ) -> list[SourceItem]:
        self.call_count += 1
        self.last_query = query
        if self._canned is not None:
            return list(self._canned[:max_results])
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        return [
            SourceItem(
                url="https://example.com/news/live-update",
                title=f"Live update ({today}): {query[:80]}",
                snippet=(
                    f"Latest report for '{query}' published on {today}. "
                    "Status is still developing; official confirmation pending."
                ),
                published_at=datetime.now(timezone.utc),
            )
        ]
