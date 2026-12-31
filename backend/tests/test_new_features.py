"""Tests for Phone+OTP, Google dev auth, channel gating, filters, and search audit fixes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.providers.llm.base import JudgeVerdict
from app.providers.llm.factory import set_llm_provider_override
from app.providers.llm.mock import MockLlmProvider
from app.providers.models import SourceItem
from app.providers.search.dates import parse_published_timestamp
from app.providers.search.factory import set_search_provider_override
from app.providers.search.mock import MockSearchProvider
from app.worker.pipeline import (
    execute_watch_check,
    filter_fresh_items,
    verify_verdict_against_sources,
)


@pytest.mark.asyncio
async def test_phone_otp_login_and_complete_profile_email(client: AsyncClient) -> None:
    send = await client.post(
        "/api/v1/auth/phone/send-otp",
        json={"phone_number": "9876543210"},
    )
    assert send.status_code == 200, send.text
    data = send.json()
    assert data["phone_number"] == "+919876543210"
    otp = data["dev_otp"]
    assert otp and len(otp) == 6

    # Wrong OTP fails with 401
    bad = await client.post(
        "/api/v1/auth/phone/verify-otp",
        json={"phone_number": "+919876543210", "code": "000000" if otp != "000000" else "111111"},
    )
    assert bad.status_code == 401

    # Right OTP signs in and returns SMS available, Email unavailable
    ok = await client.post(
        "/api/v1/auth/phone/verify-otp",
        json={"phone_number": "+919876543210", "code": otp},
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["is_new_user"] is True
    user = body["user"]
    assert user["phone_verified"] is True
    assert user["email"] is None
    assert user["needs_profile_completion"] is True
    assert user["available_channels"]["sms"] is True
    assert user["available_channels"]["email"] is False

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    # Creating a watch with notify_email=True safely disables email when phone-only
    w = await client.post(
        "/api/v1/watches",
        headers=headers,
        json={
            "title": "Phone User Watch",
            "user_prompt": "Test phone watch",
            "source_type": "WEB_SEARCH",
            "search_query": "test phone watch",
            "condition_text": "test event",
            "notify_email": True,
            "notify_sms": True,
        },
    )
    assert w.status_code == 201, w.text
    assert w.json()["notify_email"] is False
    assert w.json()["notify_sms"] is True

    # Complete profile by adding email + name
    upd = await client.patch(
        "/api/v1/users/me/preferences",
        headers=headers,
        json={"display_name": "Uday", "email": "uday@example.com"},
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["available_channels"]["email"] is True
    assert upd.json()["needs_profile_completion"] is False


@pytest.mark.asyncio
async def test_google_dev_login_link_phone_and_sms_gating(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/google/dev",
        json={"email": "guser@gmail.com", "display_name": "G User"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert body["user"]["available_channels"]["email"] is True
    assert body["user"]["available_channels"]["sms"] is False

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

    # Link phone via OTP
    link_send = await client.post(
        "/api/v1/auth/phone/link-send-otp",
        headers=headers,
        json={"phone_number": "+919988776655"},
    )
    assert link_send.status_code == 200
    link_otp = link_send.json()["dev_otp"]

    link_ok = await client.post(
        "/api/v1/auth/phone/link-verify-otp",
        headers=headers,
        json={"phone_number": "+919988776655", "code": link_otp},
    )
    assert link_ok.status_code == 200, link_ok.text
    assert link_ok.json()["phone_verified"] is True
    assert link_ok.json()["available_channels"]["sms"] is True


@pytest.mark.asyncio
async def test_watch_status_counts_category_filter_and_audited_sources(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    resp = await client.post(
        "/api/v1/auth/google/dev",
        json={"email": "filter@gmail.com", "display_name": "Filter User"},
    )
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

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

    # Run check and confirm detail response matches card + contains audited sources
    set_search_provider_override(
        MockSearchProvider(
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
    set_llm_provider_override(MockLlmProvider())

    run = await execute_watch_check(db_session, watch_id=uuid.UUID(w1.json()["id"]))
    assert run is not None

    detail = (await client.get(f"/api/v1/watches/{w1.json()['id']}", headers=headers)).json()
    assert detail["watch"]["checks_run"] == 1
    assert detail["runs_total"] == 1
    assert detail["runs"][0]["provider_name"] == "mock"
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

    # Server-side stale article filter drops old 2023 items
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

    # Numeric consistency guard catches hallucinated number (92 vs 68)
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
async def test_pro_upgrade_gives_5x_limits_and_downgrade(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/google/dev",
        json={"email": "pro@gmail.com", "display_name": "Pro User"},
    )
    assert resp.status_code == 200
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    assert resp.json()["user"]["plan_tier"] == "FREE"
    assert resp.json()["user"]["quota"]["daily_search_limit"] == 10
    assert resp.json()["user"]["active_watches_limit"] == 5

    up = await client.post("/api/v1/users/me/upgrade", headers=headers)
    assert up.status_code == 200, up.text
    pro_user = up.json()
    assert pro_user["plan_tier"] == "PRO"
    assert pro_user["quota"]["daily_search_limit"] == 50
    assert pro_user["quota"]["daily_direct_limit"] == 240
    assert pro_user["quota"]["daily_llm_limit"] == 75
    assert pro_user["quota"]["daily_email_limit"] == 50
    assert pro_user["active_watches_limit"] == 25

    down = await client.post("/api/v1/users/me/downgrade", headers=headers)
    assert down.status_code == 200
    assert down.json()["plan_tier"] == "FREE"
    assert down.json()["quota"]["daily_search_limit"] == 10


@pytest.mark.asyncio
async def test_long_voice_prompt_is_summarized(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/google/dev",
        json={"email": "voice@gmail.com", "display_name": "Voice User"},
    )
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}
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
