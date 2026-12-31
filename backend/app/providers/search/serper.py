"""Serper.dev Google Search API provider."""

from __future__ import annotations

import httpx

from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider, SearchProviderError, freshness_bucket
from app.providers.search.dates import parse_published_timestamp


class SerperSearchProvider(SearchProvider):
    name = "serper"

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
            raise SearchProviderError("Serper API key is not configured.")
        bucket = freshness_bucket(freshness_window_hrs)
        tbs_map = {"hour": "qdr:h", "day": "qdr:d", "week": "qdr:w", "month": "qdr:m"}
        headers = {
            "X-API-KEY": self._api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "q": query,
            "num": max_results,
            "tbs": tbs_map[bucket],
        }
        is_news = freshness_window_hrs <= 48
        endpoint = (
            "https://google.serper.dev/news"
            if is_news
            else "https://google.serper.dev/search"
        )
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                endpoint,
                headers=headers,
                json=payload,
            )
        if resp.status_code >= 400:
            raise SearchProviderError(
                f"Serper search failed with HTTP {resp.status_code}: {resp.text[:200]}",
                status_code=resp.status_code,
            )
        data = resp.json()
        rows = data.get("news", []) if is_news else data.get("organic", [])
        if not rows and is_news:
            rows = data.get("organic", [])
        results: list[SourceItem] = []
        for row in rows:
            url = str(row.get("link") or "").strip()
            if not url:
                continue
            results.append(
                SourceItem(
                    url=url,
                    title=str(row.get("title") or "").strip(),
                    snippet=str(row.get("snippet") or "").strip()[:1000],
                    published_at=parse_published_timestamp(row.get("date")),
                )
            )
        return results
