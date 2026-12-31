"""Brave Search API provider."""

from __future__ import annotations

import httpx

from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider, SearchProviderError, freshness_bucket
from app.providers.search.dates import parse_published_timestamp


class BraveSearchProvider(SearchProvider):
    name = "brave"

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
            raise SearchProviderError("Brave Search API key is not configured.")
        bucket = freshness_bucket(freshness_window_hrs)
        freshness_map = {"hour": "pd", "day": "pd", "week": "pw", "month": "pm"}
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self._api_key,
        }
        params = {
            "q": query,
            "count": str(max_results),
            "freshness": freshness_map[bucket],
        }
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.get(
                "https://api.search.brave.com/res/v1/web/search",
                headers=headers,
                params=params,
            )
        if resp.status_code >= 400:
            raise SearchProviderError(
                f"Brave search failed with HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        results: list[SourceItem] = []
        for row in data.get("web", {}).get("results", []):
            url = str(row.get("url") or "").strip()
            if not url:
                continue
            results.append(
                SourceItem(
                    url=url,
                    title=str(row.get("title") or "").strip(),
                    snippet=str(row.get("description") or "").strip()[:1000],
                    published_at=parse_published_timestamp(
                        row.get("page_age") or row.get("age")
                    ),
                )
            )
        return results
