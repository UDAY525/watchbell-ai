"""Direct webpage fetcher using httpx (SSRF-safe) + trafilatura / BeautifulSoup."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import httpx
from bs4 import BeautifulSoup

from app.providers.fetchers.http_safe import safe_fetch
from app.providers.models import FetchResult, SourceItem
from app.security.ssrf import ResolverFn, default_resolve_host


def extract_webpage_item(url: str, raw_bytes: bytes) -> SourceItem:
    html_text = raw_bytes.decode("utf-8", errors="replace")
    soup = BeautifulSoup(html_text, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else url

    extracted: str | None = None
    try:
        import trafilatura

        extracted = trafilatura.extract(
            html_text,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
        )
    except Exception:
        extracted = None

    if not extracted:
        for tag in soup(["script", "style", "noscript", "header", "footer", "nav"]):
            tag.decompose()
        extracted = soup.get_text(" ", strip=True)

    snippet = " ".join((extracted or "").split())[:2000]
    return SourceItem(
        url=url,
        title=title[:240],
        snippet=snippet,
        published_at=datetime.now(timezone.utc),
    )


async def fetch_webpage(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    resolver: ResolverFn = default_resolve_host,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FetchResult:
    status, final_url, body, new_etag, new_lm = await safe_fetch(
        url,
        etag=etag,
        last_modified=last_modified,
        resolver=resolver,
        transport=transport,
    )
    if status == 304:
        return FetchResult(
            items=[],
            not_modified=True,
            etag=new_etag,
            last_modified=new_lm,
            provider_name="webpage",
        )
    if status >= 400:
        raise RuntimeError(f"Webpage fetch failed for {final_url} with HTTP {status}")

    item = await asyncio.to_thread(extract_webpage_item, final_url, body)
    return FetchResult(
        items=[item] if item.snippet else [],
        not_modified=False,
        etag=new_etag,
        last_modified=new_lm,
        provider_name="webpage",
    )
