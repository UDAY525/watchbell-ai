"""Deterministic mock LLM provider for local dev and automated testing."""

from __future__ import annotations

import re
from datetime import datetime

from app.providers.llm.base import JudgeVerdict, LlmProvider, ParsedWatchPlan, SourceType, WatchMode
from app.providers.models import SourceItem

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
    """Extract concise (title, search_query, condition_text, was_summarized) from long input."""
    clean = " ".join(raw.split())
    was_long = len(clean) > 140 or clean.count(".") >= 2 or clean.count(",") >= 3

    # Remove conversational filler prefixes iteratively
    core = clean
    for _ in range(3):
        stripped = _FILLER_PREFIX_RE.sub("", core).strip(" ,.;:")
        if stripped == core:
            break
        core = stripped

    if not was_long:
        return core[:72] or clean[:72], core[:120] or clean[:120], clean, False

    # Keep the highest-signal first clause / sentence for title and query
    clauses = [c.strip() for c in re.split(r"[.!?\n]+|,\s+(?:and|also|then|but|so)\s+", core) if c.strip()]
    primary = clauses[0] if clauses else core

    # Strip common stop words for search query precision
    stop_words = {
        "the", "and", "for", "that", "this", "with", "from", "into", "about",
        "would", "could", "should", "really", "actually", "please", "thank",
        "thanks", "because", "want", "need", "soon", "possible", "immediately",
        "update", "updates", "know", "very", "much", "also", "then",
    }
    query_tokens: list[str] = []
    seen_tok: set[str] = set()
    for tok in re.findall(r"[A-Za-z0-9+.'-]+", core):
        low = tok.lower()
        if low in stop_words or len(low) <= 1 or low in seen_tok:
            continue
        seen_tok.add(low)
        query_tokens.append(tok)
        if len(query_tokens) >= 12:
            break

    title = (primary[:64].rsplit(" ", 1)[0] if len(primary) > 64 else primary).strip(" ,.;:")
    if not title:
        title = clean[:64]
    title = title[0].upper() + title[1:]
    query = " ".join(query_tokens) if query_tokens else title
    condition = primary[:220] if len(primary) > 20 else clean[:220]
    return title, query[:160], condition, True


class MockLlmProvider(LlmProvider):
    name = "mock"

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

        # Edge case #10: detect vague / ambiguous prompts
        words = clean.split()
        if len(words) < 4 or any(re.match(pat, lower) for pat in _VAGUE_PATTERNS):
            return ParsedWatchPlan(
                needs_clarification=True,
                clarification_question="Which specific milestone or outcome should trigger your alert?",
                clarification_suggestions=[
                    "Remind me when Virat Kohli crosses 90 runs in today's match",
                    "Check daily if SSC CGL 2027 official notification is released",
                    "Let me know the decision once today's Federal Reserve meeting ends",
                ],
            )

        url_match = _URL_RE.search(clean)
        target_url = url_match.group(0).rstrip(".,)") if url_match else None
        is_rss = bool(target_url and ("rss" in lower or "feed" in lower or target_url.endswith(".xml")))
        source_type: SourceType = (
            "RSS_FEED" if is_rss else ("DIRECT_URL" if target_url else "WEB_SEARCH")
        )

        mode: WatchMode = (
            "RECURRING"
            if any(k in lower for k in ("whenever", "every time", "each time"))
            else "ONE_SHOT"
        )

        short_title, smart_query, smart_cond, was_summarized = summarize_long_prompt(clean)
        summary_note = (
            "We summarized your long note into a clear, focused watch plan."
            if was_summarized
            else None
        )

        if any(k in lower for k in ("kohli", "cricket", "match", "runs", "score", "goal", "ipl", "wicket")):
            return ParsedWatchPlan(
                title=short_title,
                source_type=source_type,
                search_query=None if target_url else smart_query,
                target_url=target_url,
                condition_text=smart_cond,
                category="SPORTS",
                mode=mode,
                check_interval_sec=300,  # 5m burst (max 4h/8h TTL)
                freshness_window_hrs=6,
                ttl_hours=8,
                was_summarized=was_summarized,
                summary_note=summary_note,
            )

        if any(k in lower for k in ("ssc", "upsc", "jee", "neet", "exam", "notification", "admit card", "result")):
            return ParsedWatchPlan(
                title=short_title,
                source_type=source_type,
                search_query=None if target_url else smart_query,
                target_url=target_url,
                condition_text=smart_cond,
                category="EXAMS",
                mode=mode,
                check_interval_sec=86400,  # 24h
                freshness_window_hrs=168,
                ttl_hours=24 * 90,
                was_summarized=was_summarized,
                summary_note=summary_note,
            )

        if any(k in lower for k in ("fed ", "federal reserve", "meeting", "decision", "summit", "verdict", "earnings")):
            return ParsedWatchPlan(
                title=short_title,
                source_type=source_type,
                search_query=None if target_url else smart_query,
                target_url=target_url,
                condition_text=smart_cond,
                category="MEETINGS",
                mode=mode,
                check_interval_sec=900,
                freshness_window_hrs=12,
                ttl_hours=24,
                was_summarized=was_summarized,
                summary_note=summary_note,
            )

        if any(k in lower for k in ("price", "discount", "stock", "release", "launch", "flagship", "model")):
            return ParsedWatchPlan(
                title=short_title,
                source_type=source_type,
                search_query=None if target_url else smart_query,
                target_url=target_url,
                condition_text=smart_cond,
                category="NEWS" if ("release" in lower or "launch" in lower or "model" in lower) else "PRICE",
                mode=mode,
                check_interval_sec=21600 if mode == "RECURRING" else 3600,
                freshness_window_hrs=24,
                ttl_hours=24 * 30 if mode == "RECURRING" else 24 * 7,
                was_summarized=was_summarized,
                summary_note=summary_note,
            )

        return ParsedWatchPlan(
            title=short_title,
            source_type=source_type,
            search_query=None if target_url else smart_query,
            target_url=target_url,
            condition_text=smart_cond,
            category="GENERAL",
            mode=mode,
            check_interval_sec=900,
            freshness_window_hrs=24,
            ttl_hours=24 * 7,
            was_summarized=was_summarized,
            summary_note=summary_note,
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

        # Conservative mock heuristic: match only if item contains explicit keyword 'MATCH_CONFIRMED'
        # or substantial token overlap with condition_text (> 60%)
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
            snippet_quote = best_item.snippet[:160] if best_item.snippet else best_item.title
            return JudgeVerdict(
                matched=True,
                confidence=round(min(0.95, 0.75 + best_ratio * 0.2), 2),
                headline=best_item.title[:160],
                summary=best_item.snippet[:240] or best_item.title,
                evidence_quote=snippet_quote,
                source_url=best_item.url,
                is_stale_or_old_event=False,
            )
        return JudgeVerdict(matched=False, confidence=round(best_ratio * 0.6, 2))
