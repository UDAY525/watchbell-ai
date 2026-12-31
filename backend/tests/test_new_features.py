"""Tests for real fail-closed providers, channel gating, filters, search audit, and summarization."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.providers.llm.base import JudgeVerdict
from app.providers.llm.factory import set_llm_provider_override
from app.providers.models import SourceItem
from app.providers.search.dates import parse_published_timestamp
from app.providers.search.factory import set_search_provider_override
from app.worker.pipeline import (
    execute_watch_check,
    filter_fresh_items,
    verify_verdict_against_sources,
)
from tests.conftest import register_and_login
from tests.fakes import FakeLlmProvider, FakeSearchProvider


@pytest.mark.asyncio
async def test_unconfigured_providers_fail_closed_with_503(client: AsyncClient) -> None:
    # Auth config exposes real disabled status (no dev simulators!)
    cfg = (await client.get("/api/v1/auth/config")).json()
    assert cfg["google_enabled"] is False
    assert cfg["sms_enabled"] is False
    assert cfg["search_enabled"] is False
    assert cfg["ai_enabled"] is False
    assert cfg["billing_enabled"] is False
    assert cfg["search_provider"] == "gemini_grounding"

    # Dev Google endpoint must no longer exist
    dev_g = await client.post(
        "/api/v1/auth/google/dev",
        json={"email": "x@gmail.com", "display_name": "X"},
    )
    assert dev_g.status_code in (404, 405)

    # Real OTP send fails closed with 503 when Twilio isn't configured (never leaks dev_otp!)
    otp = await client.post(
        "/api/v1/auth/phone/send-otp",
        json={"phone_number": "+919876543210"},
    )
    assert otp.status_code == 503
    assert "TWILIO" in otp.json()["detail"]

    # AI parse fails closed with 503 when GEMINI_API_KEY isn't configured
    _, headers = await register_and_login(client, email="realcheck@example.com")
    parse = await client.post(
        "/api/v1/watches/parse",
        headers=headers,
        json={"prompt": "Remind me when Virat Kohli reaches 90"},
    )
    assert parse.status_code == 503
    assert "GEMINI_API_KEY" in parse.json()["detail"]

    # Pro upgrade fails closed with 503 when Razorpay isn't configured (never fake-upgrades!)
    up = await client.post("/api/v1/users/me/upgrade", headers=headers)
    assert up.status_code == 503
    assert "RAZORPAY" in up.json()["detail"]


@pytest.mark.asyncio
async def test_channel_gating_without_phone(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, email="gating@example.com")
    me = (await client.get("/api/v1/users/me", headers=headers)).json()
    assert me["available_channels"]["email"] is True
    assert me["available_channels"]["sms"] is False

    # Cannot enable SMS before verifying phone
    blocked = await client.post(
        "/api/v1/watches",
        headers=headers,
        json={
            "title": "SMS Blocked",
            "user_prompt": "Test sms block",
            "source_type": "WEB_SEARCH",
            "search_query": "test sms block",
            "condition_text": "something",
            "notify_sms": True,
        },
    )
    assert blocked.status_code == 400


@pytest.mark.asyncio
async def test_watch_status_counts_category_filter_and_audited_sources(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    _, headers = await register_and_login(client, email="filter@example.com")

    w1 = await client.post(
        "/api/v1/watches",
        headers=headers,
        json={
            "title": "Cricket Watch",
            "user_prompt": "Kohli score",
            "source_type": "WEB_SEARCH",
            "search_query": "kohli live score audit",
            "condition_text": "score >= 90",
            "category": "SPORTS",
        },
    )
    w2 = await client.post(
        "/api/v1/watches",
        headers=headers,
        json={
            "title": "Exam Watch",
            "user_prompt": "SSC exam",
            "source_type": "WEB_SEARCH",
            "search_query": "ssc cgl 2027",
            "condition_text": "notification released",
            "category": "EXAMS",
        },
    )
    assert w1.status_code == 201 and w2.status_code == 201
    await client.patch(
        f"/api/v1/watches/{w2.json()['id']}",
        headers=headers,
        json={"status": "PAUSED"},
    )

    lst = (await client.get("/api/v1/watches?status=PAUSED", headers=headers)).json()
    assert len(lst["items"]) == 1
    assert lst["items"][0]["id"] == w2.json()["id"]
    assert lst["status_counts"]["ALL"] == 2
    assert lst["status_counts"]["ACTIVE"] == 1
    assert lst["status_counts"]["PAUSED"] == 1

    cat_lst = (await client.get("/api/v1/watches?category=SPORTS", headers=headers)).json()
    assert len(cat_lst["items"]) == 1
    assert cat_lst["items"][0]["id"] == w1.json()["id"]

    bad_status = await client.get("/api/v1/watches?status=BOGUS", headers=headers)
    assert bad_status.status_code == 400

    set_search_provider_override(
        FakeSearchProvider(
            canned_results=[
                SourceItem(
                    url="https://cricket.example/live-card",
                    title="IND vs AUS live scorecard",
                    snippet="Kohli batting steadily on 72.",
                    published_at=datetime.now(timezone.utc),
                )
            ]
        )
    )
    set_llm_provider_override(FakeLlmProvider())

    run = await execute_watch_check(db_session, watch_id=uuid.UUID(w1.json()["id"]))
    assert run is not None

    detail = (await client.get(f"/api/v1/watches/{w1.json()['id']}", headers=headers)).json()
    assert detail["watch"]["checks_run"] == 1
    assert detail["runs_total"] == 1
    assert detail["runs"][0]["provider_name"] == "fake_search"
    assert len(detail["runs"][0]["sources"]) == 1
    assert detail["runs"][0]["sources"][0]["url"] == "https://cricket.example/live-card"


def test_search_timestamp_parser_fresh_filter_and_numeric_guard() -> None:
    now = datetime.now(timezone.utc)
    rel = parse_published_timestamp("3 hours ago")
    assert rel is not None and (now - rel) < timedelta(hours=3, minutes=5)
    iso = parse_published_timestamp("2026-12-30T10:00:00Z")
    assert iso is not None and iso.year == 2026
    rfc = parse_published_timestamp("Wed, 30 Dec 2026 10:00:00 GMT")
    assert rfc is not None and rfc.day == 30

    old_item = SourceItem(
        url="https://old.example/2023",
        title="2023 score",
        snippet="Kohli scored 95",
        published_at=now - timedelta(days=365),
    )
    fresh_item = SourceItem(
        url="https://new.example/today",
        title="Today score",
        snippet="Kohli batting on 68",
        published_at=now - timedelta(minutes=30),
    )
    kept, dropped = filter_fresh_items(
        [old_item, fresh_item], freshness_window_hrs=6, now_utc=now
    )
    assert dropped == 1
    assert len(kept) == 1 and kept[0].url == fresh_item.url

    hallucinated_num = JudgeVerdict(
        matched=True,
        confidence=0.95,
        evidence_quote="Kohli batting on 92",
        source_url=fresh_item.url,
        is_stale_or_old_event=False,
    )
    ok, reason = verify_verdict_against_sources(
        verdict=hallucinated_num,
        fetched_items=[fresh_item],
        confidence_threshold=0.80,
    )
    assert not ok
    assert reason and "number" in reason.lower()


@pytest.mark.asyncio
async def test_long_voice_prompt_is_summarized_via_llm(client: AsyncClient) -> None:
    set_llm_provider_override(FakeLlmProvider())
    _, headers = await register_and_login(client, email="voice@example.com")
    long_prompt = (
        "Hey WatchBell please can you remind me as soon as possible when Virat Kohli "
        "crosses 90 runs in today's match against Australia because I am stuck in a "
        "meeting right now and really do not want to miss his century moment, also "
        "make sure you only notify me once and stop automatically after that."
    )
    parsed = await client.post(
        "/api/v1/watches/parse",
        headers=headers,
        json={"prompt": long_prompt},
    )
    assert parsed.status_code == 200, parsed.text
    data = parsed.json()
    assert data["needs_clarification"] is False
    assert data["was_summarized"] is True
    assert data["summary_note"]
    assert len(data["title"]) <= 72
    assert data["category"] == "SPORTS"
