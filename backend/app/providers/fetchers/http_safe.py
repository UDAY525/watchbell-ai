"""SSRF-safe HTTP fetching with manual redirect validation and 2 MB body cap."""

from __future__ import annotations

from urllib.parse import urljoin

import httpx

from app.config import get_settings
from app.security.ssrf import ResolverFn, default_resolve_host, validate_url_ssrf

MAX_REDIRECTS = 5


async def safe_fetch(
    url: str,
    *,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout_sec: float = 15.0,
    max_bytes: int | None = None,
    resolver: ResolverFn = default_resolve_host,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[int, str, bytes, str | None, str | None]:
    """Fetch URL with SSRF validation on every redirect hop and strict size cap.

    Returns (status_code, final_url, body_bytes, etag, last_modified).
    """
    settings = get_settings()
    limit_bytes = max_bytes if max_bytes is not None else settings.max_fetch_bytes
    current_url = await validate_url_ssrf(url, resolver=resolver)

    headers: dict[str, str] = {
        "User-Agent": "WatchBellBot/1.0 (+https://watchbell.app)",
        "Accept": "text/html,application/xhtml+xml,application/xml,application/rss+xml,application/atom+xml;q=0.9,*/*;q=0.8",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    async with httpx.AsyncClient(
        timeout=timeout_sec,
        follow_redirects=False,
        transport=transport,
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            async with client.stream("GET", current_url, headers=headers) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        raise ValueError("Redirect response missing Location header.")
                    next_url = urljoin(current_url, location)
                    current_url = await validate_url_ssrf(next_url, resolver=resolver)
                    continue

                if resp.status_code == 304:
                    return (
                        304,
                        current_url,
                        b"",
                        resp.headers.get("etag") or etag,
                        resp.headers.get("last-modified") or last_modified,
                    )

                content_length = resp.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > limit_bytes:
                    raise ValueError(
                        f"Response size ({content_length} bytes) exceeds {limit_bytes} byte cap."
                    )

                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes(chunk_size=16384):
                    total += len(chunk)
                    if total > limit_bytes:
                        raise ValueError(
                            f"Response body exceeded {limit_bytes} byte security limit."
                        )
                    chunks.append(chunk)

                return (
                    resp.status_code,
                    current_url,
                    b"".join(chunks),
                    resp.headers.get("etag"),
                    resp.headers.get("last-modified"),
                )

    raise ValueError(f"Too many redirects (max {MAX_REDIRECTS}).")
