"""Test-only fakes for SearchProvider and LlmProvider (never imported by app runtime)."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from app.providers.llm.base import JudgeVerdict, LlmProvider, ParsedWatchPlan, SourceType, WatchMode
from app.providers.models import SourceItem
from app.providers.search.base import SearchProvider

_VAGUE_PATTERNS = (
    r"^tell me when (the )?(match|event|news|game|meeting|thing) happens\.?$",
    r"^notify me( about)? (it|something|news|updates?)\.?$",
    r"^watch (this|it|something)\.?$",
    r"^let me know\.?$",
)

_URL_RE = re.compile(r"https?://[^\s<>\"']+")

_FILLER_PREFIX_RE = re.compile(
    r"^(?:hey|hi|hello|please|can you|could you|i want you to|i would like you to|"
    r"kindly|just|watchbell|tell me|remind me|notify me|alert me|let me know|"
    r"check for me|keep an eye on|keep watching)\s+(?:when|if|once|whenever|about|that)?\s*",
    re.IGNORECASE,
)


def summarize_long_prompt(raw: str) -> tuple[str, str, str, bool]:
    clean = " ".join(raw.split())
    was_long = len(clean) > 140 or clean.count(".") >= 2 or clean.count(",") >= 3
    core = clean
    for _ in range(3):
        stripped = _FILLER_PREFIX_RE.sub("", core).strip(" ,.;:")
        if stripped == core:
            break
        core = stripped
    if not was_long:
        return core[:72] or clean[:72], core[:120] or clean[:120], clean, False
    clauses = [
        c.strip()
        for c in re.split(r"[.!?\n]+|,\s+(?:and|also|then|but|so)\s+", core)
        if c.strip()
    ]
    primary = clauses[0] if clauses else core
    title = (primary[:64].rsplit(" ", 1)[0] if len(primary) > 64 else primary).strip(" ,.;:")
    title = title[0].upper() + title[1:] if title else clean[:64]
    return title, title[:120], primary[:220], True


class FakeSearchProvider(SearchProvider):
    name = "fake_search"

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
                snippet=f"Latest report for '{query}' published on {today}.",
                published_at=datetime.now(timezone.utc),
            )
        ]


class FakeLlmProvider(LlmProvider):
    name = "fake_llm"

    def __init__(self, canned_verdict: JudgeVerdict | None = None) -> None:
        self._canned_verdict = canned_verdict
        self.judge_call_count = 0
        self.parse_call_count = 0

    async def parse_watch_prompt(
        self,
        *,
        prompt: str,
        user_timezone: str,
        now_utc: datetime,
    ) -> ParsedWatchPlan:
        self.parse_call_count += 1
        clean = prompt.strip()
        lower = clean.lower()
        words = clean.split()
        if len(words) < 4 or any(re.match(pat, lower) for pat in _VAGUE_PATTERNS):
            return ParsedWatchPlan(
                needs_clarification=True,
                clarification_question="Which specific milestone should trigger your alert?",
                clarification_suggestions=[
                    "Remind me when Virat Kohli crosses 90 runs in today's match",
                    "Check daily if SSC CGL 2027 official notification is released",
                ],
            )
        url_match = _URL_RE.search(clean)
        target_url = url_match.group(0).rstrip(".,)") if url_match else None
        source_type: SourceType = (
            "RSS_FEED" if (target_url and "rss" in lower) else ("DIRECT_URL" if target_url else "WEB_SEARCH")
        )
        mode: WatchMode = "RECURRING" if "whenever" in lower else "ONE_SHOT"
        title, query, cond, was_sum = summarize_long_prompt(clean)
        category = "SPORTS" if any(k in lower for k in ("kohli", "cricket", "runs")) else "GENERAL"
        return ParsedWatchPlan(
            title=title,
            source_type=source_type,
            search_query=None if target_url else query,
            target_url=target_url,
            condition_text=cond,
            category=category,
            mode=mode,
            check_interval_sec=300 if category == "SPORTS" else 900,
            freshness_window_hrs=6 if category == "SPORTS" else 24,
            ttl_hours=8 if category == "SPORTS" else 24,
            was_summarized=was_sum,
            summary_note="Summarized your long note into a clear watch plan." if was_sum else None,
        )

    async def judge_sources(
        self,
        *,
        condition_text: str,
        user_prompt: str,
        freshness_window_hrs: int,
        user_timezone: str,
        now_utc: datetime,
        items: list[SourceItem],
    ) -> JudgeVerdict:
        self.judge_call_count += 1
        if self._canned_verdict is not None:
            return self._canned_verdict
        if not items:
            return JudgeVerdict(matched=False, confidence=0.0)
        cond_tokens = {t for t in re.findall(r"[a-z0-9]{4,}", condition_text.lower())}
        best_item: SourceItem | None = None
        best_ratio = 0.0
        for item in items:
            text = f"{item.title} {item.snippet}".lower()
            if "match_confirmed" in text:
                best_item = item
                best_ratio = 0.95
                break
            if cond_tokens:
                hits = sum(1 for t in cond_tokens if t in text)
                ratio = hits / len(cond_tokens)
                if ratio > best_ratio:
                    best_ratio = ratio
                    best_item = item
        if best_item and best_ratio >= 0.70:
            return JudgeVerdict(
                matched=True,
                confidence=round(min(0.95, 0.75 + best_ratio * 0.2), 2),
                headline=best_item.title[:160],
                summary=best_item.snippet[:240] or best_item.title,
                evidence_quote=(best_item.snippet[:160] or best_item.title),
                source_url=best_item.url,
                is_stale_or_old_event=False,
            )
        return JudgeVerdict(matched=False, confidence=round(best_ratio * 0.6, 2))
