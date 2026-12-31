"""Live web search via Gemini Google Search Grounding (1 key for both search & AI!).

Uses current google-genai SDK forms:
  from google import genai
  from google.genai import types
  types.Tool(google_search=types.GoogleSearch())
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider, SearchProviderError


class GeminiGroundingSearchProvider(SearchProvider):
    name = "gemini_grounding"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash-lite",
    ) -> None:
        self._api_key = api_key
        self._model = model

    def _search_sync(
        self,
        *,
        query: str,
        freshness_window_hrs: int,
        max_results: int,
    ) -> list[SourceItem]:
        if not self._api_key:
            raise SearchProviderError(
                "GEMINI_API_KEY is not configured. Add your Gemini API key in .env to enable live Google Search."
            )

        from google import genai
        from google.genai import types

        now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        client = genai.Client(api_key=self._api_key)
        prompt = (
            f"Current UTC time: {now_str}.\n"
            f"Search Google for the latest factual updates about: {query}\n"
            f"Focus strictly on sources from the last {freshness_window_hrs} hours when available. "
            "Provide concise factual findings with exact numbers and dates directly from search results."
        )
        grounding_tool = types.Tool(google_search=types.GoogleSearch())
        config = types.GenerateContentConfig(
            tools=[grounding_tool],
            temperature=0.0,
        )
        response = client.models.generate_content(
            model=self._model,
            contents=prompt,
            config=config,
        )

        items: list[SourceItem] = []
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return items

        metadata = getattr(candidates[0], "grounding_metadata", None)
        if metadata is None:
            return items

        chunks = getattr(metadata, "grounding_chunks", None) or []
        supports = getattr(metadata, "grounding_supports", None) or []

        # Map chunk index -> supporting verbatim text segments returned by grounding
        chunk_snippets: dict[int, list[str]] = {}
        for support in supports:
            seg = getattr(support, "segment", None)
            seg_text = str(getattr(seg, "text", "") or "").strip() if seg else ""
            indices = getattr(support, "grounding_chunk_indices", None) or []
            if not seg_text:
                continue
            for idx in indices:
                chunk_snippets.setdefault(int(idx), []).append(seg_text)

        fallback_summary = str(getattr(response, "text", "") or "").strip()

        for idx, chunk in enumerate(chunks):
            if len(items) >= max_results:
                break
            web = getattr(chunk, "web", None)
            if web is None:
                continue
            url = str(getattr(web, "uri", "") or "").strip()
            title = str(getattr(web, "title", "") or url).strip()
            if not url:
                continue
            joined_snippets = " ".join(chunk_snippets.get(idx, [])).strip()
            snippet = (joined_snippets or fallback_summary)[:1000]
            items.append(
                SourceItem(
                    url=url,
                    title=title[:240],
                    snippet=snippet,
                    published_at=None,
                )
            )
        return items

    async def search(
        self,
        *,
        query: str,
        freshness_window_hrs: int,
        max_results: int = 8,
    ) -> list[SourceItem]:
        if not self._api_key:
            raise SearchProviderError(
                "GEMINI_API_KEY is not configured. Add your Gemini API key in .env to enable live Google Search.",
                status_code=503,
            )
        try:
            return await asyncio.to_thread(
                self._search_sync,
                query=query,
                freshness_window_hrs=freshness_window_hrs,
                max_results=max_results,
            )
        except SearchProviderError:
            raise
        except Exception as exc:
            raise SearchProviderError(f"Gemini Google Search grounding failed: {exc}") from exc
