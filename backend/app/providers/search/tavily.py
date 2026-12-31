"""Tavily Search API provider."""

from __future__ import annotations

import httpx

from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider, SearchProviderError
from app.providers.search.dates import parse_published_timestamp


class TavilySearchProvider(SearchProvider):
    name = "tavily"

    def __init__(self, api_key: str, *, timeout_sec: float = 15.0) -> None:
        self._api_key = api_key
        self._timeout = timeout_sec

    async def search(
        self,
        *,
        query: str,
        freshness_window_hrs: int,
        max_results: int = 8,
    ) -> list[SourceItem]:
        if not self._api_key:
            raise SearchProviderError("Tavily API key is not configured.")
        days = max(1, (freshness_window_hrs + 23) // 24)
        time_range = (
            "day"
            if freshness_window_hrs <= 24
            else ("week" if freshness_window_hrs <= 168 else "month")
        )
        payload = {
            "api_key": self._api_key,
            "query": query,
            "search_depth": "advanced" if freshness_window_hrs <= 24 else "basic",
            "topic": "news" if freshness_window_hrs <= 72 else "general",
            "time_range": time_range,
            "days": min(days, 365),
            "max_results": max_results,
            "include_answer": False,
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post("https://api.tavily.com/search", json=payload)
        if resp.status_code >= 400:
            raise SearchProviderError(
                f"Tavily search failed with HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        results: list[SourceItem] = []
        for row in data.get("results", []):
            url = str(row.get("url") or "").strip()
            if not url:
                continue
            results.append(
                SourceItem(
                    url=url,
                    title=str(row.get("title") or "").strip(),
                    snippet=str(row.get("content") or "").strip()[:1000],
                    published_at=parse_published_timestamp(row.get("published_date")),
                )
            )
        return results
