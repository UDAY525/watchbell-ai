"""Shared timestamp parsing helper for live search providers."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

_REL_RE = re.compile(
    r"(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago",
    re.IGNORECASE,
)


def parse_published_timestamp(raw: object) -> datetime | None:
    """Parse ISO-8601, RFC-2822, or relative ('3 hours ago') timestamps into UTC datetime."""
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None

    # Relative phrasing (e.g., Serper/Brave: "2 hours ago", "1 day ago")
    rel = _REL_RE.search(text)
    if rel:
        qty = int(rel.group(1))
        unit = rel.group(2).lower()
        now = datetime.now(timezone.utc)
        if unit == "second":
            return now - timedelta(seconds=qty)
        if unit == "minute":
            return now - timedelta(minutes=qty)
        if unit == "hour":
            return now - timedelta(hours=qty)
        if unit == "day":
            return now - timedelta(days=qty)
        if unit == "week":
            return now - timedelta(weeks=qty)
        if unit == "month":
            return now - timedelta(days=qty * 30)
        if unit == "year":
            return now - timedelta(days=qty * 365)

    # ISO-8601
    try:
        iso_norm = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso_norm)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass

    # RFC-2822 / HTTP-date
    try:
        dt = parsedate_to_datetime(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        pass

    # Simple YYYY-MM-DD / "Jan 5, 2026"
    for fmt in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    return None
