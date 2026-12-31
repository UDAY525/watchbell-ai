"""Shared source item representation and SHA-256 fingerprint helpers."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_TRACKING_PARAMS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "fbclid",
        "gclid",
        "ref",
        "mc_cid",
        "mc_eid",
    }
)


def canonicalize_url(raw_url: str) -> str:
    url = raw_url.strip()
    if not url:
        return ""
    parsed = urlparse(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _TRACKING_PARAMS
    ]
    params.sort()
    return urlunparse((scheme, netloc, path, "", urlencode(params), ""))


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


@dataclass(frozen=True)
class SourceItem:
    url: str
    title: str
    snippet: str
    published_at: datetime | None = None

    @property
    def canonical_url(self) -> str:
        return canonicalize_url(self.url)

    def fingerprint(self) -> str:
        """Compute SHA-256 fingerprint for zero-LLM dedup gate."""
        payload = f"{self.canonical_url}|{normalize_text(self.title)}|{normalize_text(self.snippet)}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def to_cache_dict(self) -> dict[str, str | None]:
        return {
            "url": self.url,
            "title": self.title,
            "snippet": self.snippet,
            "published_at": self.published_at.isoformat() if self.published_at else None,
        }

    @classmethod
    def from_cache_dict(cls, data: dict[str, str | None]) -> SourceItem:
        pub_raw = data.get("published_at")
        pub_dt = datetime.fromisoformat(pub_raw) if pub_raw else None
        return cls(
            url=str(data.get("url") or ""),
            title=str(data.get("title") or ""),
            snippet=str(data.get("snippet") or ""),
            published_at=pub_dt,
        )


@dataclass(frozen=True)
class FetchResult:
    items: list[SourceItem]
    not_modified: bool = False
    etag: str | None = None
    last_modified: str | None = None
    cache_hit: bool = False
    provider_name: str = "unknown"
