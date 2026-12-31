"""RSS/Atom feed fetcher using httpx (SSRF-safe) + feedparser."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from time import struct_time

import feedparser
import httpx
from bs4 import BeautifulSoup

from app.providers.fetchers.http_safe import safe_fetch
from app.providers.models import FetchResult, SourceItem
from app.security.ssrf import ResolverFn, default_resolve_host


def _parse_struct_time(value: struct_time | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime(
            value.tm_year,
            value.tm_mon,
            value.tm_mday,
            value.tm_hour,
            value.tm_min,
            value.tm_sec,
            tzinfo=timezone.utc,
        )
    except ValueError:
        return None


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    if "<" in raw and ">" in raw:
        return BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    return " ".join(raw.split())


def parse_rss_bytes(raw_bytes: bytes, max_items: int = 15) -> list[SourceItem]:
    parsed = feedparser.parse(raw_bytes)
    items: list[SourceItem] = []
    for entry in parsed.entries[:max_items]:
        link = str(entry.get("link") or "").strip()
        title = _clean_html(str(entry.get("title") or ""))
        summary_raw = str(entry.get("summary") or entry.get("description") or "")
        snippet = _clean_html(summary_raw)[:1000]
        if not link:
            continue
        pub_dt = _parse_struct_time(
            entry.get("published_parsed") or entry.get("updated_parsed")
        )
        items.append(
            SourceItem(url=link, title=title or link, snippet=snippet, published_at=pub_dt)
        )
    return items


async def fetch_rss(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    max_items: int = 15,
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
            provider_name="rss",
        )
    if status >= 400:
        raise RuntimeError(f"RSS fetch failed for {final_url} with HTTP {status}")

    items = await asyncio.to_thread(parse_rss_bytes, body, max_items)
    return FetchResult(
        items=items,
        not_modified=False,
        etag=new_etag,
        last_modified=new_lm,
        provider_name="rss",
    )
