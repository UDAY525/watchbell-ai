"""Single-use 30s SSE ticket broker and Redis Pub/Sub event broadcaster.

Applies Section 9 Lesson #11:
- Never pass JWT in ?token= query param.
- Mint a 30s single-use ticket stored in Redis and consumed atomically via GETDEL.
- Return 401 JSON directly when ticket is invalid (even if Accept: text/event-stream).
- Publish events ONLY AFTER DB commit.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

from app.auth.router import get_current_user
from app.config import get_settings
from app.errors import problem_response
from app.models import User
from app.redis_client import get_redis
from app.security.crypto import generate_opaque_token, sha256_hex

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/events", tags=["events"])


class TicketResponse(BaseModel):
    ticket: str
    expires_in_sec: int


def user_channel(user_id: uuid.UUID | str) -> str:
    return f"watchbell:events:{user_id}"


async def publish_user_event(
    user_id: uuid.UUID | str,
    event_type: str,
    payload: dict[str, Any],
) -> None:
    """Publish a JSON event to the user's Redis Pub/Sub channel (call POST-COMMIT only)."""
    try:
        redis = get_redis()
        message = json.dumps({"type": event_type, "data": payload}, default=str)
        await redis.publish(user_channel(user_id), message)
    except Exception as exc:
        logger.debug("SSE publish skipped/failed: %s", exc)


@router.post("/ticket", response_model=TicketResponse)
async def mint_sse_ticket(
    current_user: User = Depends(get_current_user),
) -> TicketResponse:
    settings = get_settings()
    ticket = generate_opaque_token(24)
    key = f"sse:ticket:{sha256_hex(ticket)}"
    redis = get_redis()
    await redis.set(key, str(current_user.id), ex=settings.sse_ticket_ttl_sec)
    return TicketResponse(ticket=ticket, expires_in_sec=settings.sse_ticket_ttl_sec)


@router.get("/stream", response_model=None)
async def stream_events(
    request: Request,
    ticket: str = Query(default=""),
) -> StreamingResponse | JSONResponse:
    if not ticket:
        return problem_response(
            status=401,
            title="Unauthorized",
            detail="Missing SSE ticket.",
            instance=str(request.url.path),
            error_type="https://watchbell.app/errors/invalid-ticket",
        )

    redis = get_redis()
    key = f"sse:ticket:{sha256_hex(ticket)}"
    try:
        user_id = await redis.getdel(key)
    except AttributeError:
        # Compatibility fallback for older Redis servers without GETDEL
        user_id = await redis.get(key)
        if user_id:
            await redis.delete(key)
    except Exception:
        user_id = None

    if not user_id:
        return problem_response(
            status=401,
            title="Unauthorized",
            detail="Invalid, expired, or already-used SSE ticket.",
            instance=str(request.url.path),
            error_type="https://watchbell.app/errors/invalid-ticket",
        )

    channel_name = user_channel(str(user_id))

    async def event_generator() -> AsyncGenerator[str, None]:
        pubsub = redis.pubsub()
        await pubsub.subscribe(channel_name)
        try:
            yield 'event: connected\ndata: {"status":"ok"}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if msg and msg.get("type") == "message":
                    raw = msg.get("data")
                    if isinstance(raw, str):
                        try:
                            parsed = json.loads(raw)
                            ev_type = parsed.get("type", "message")
                            ev_data = json.dumps(parsed.get("data", {}))
                            yield f"event: {ev_type}\ndata: {ev_data}\n\n"
                        except json.JSONDecodeError:
                            yield f"event: message\ndata: {raw}\n\n"
                else:
                    # Heartbeat keep-alive comment
                    yield ": keepalive\n\n"
                    await asyncio.sleep(5)
        finally:
            try:
                await pubsub.unsubscribe(channel_name)
                await pubsub.aclose()
            except Exception:
                pass

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
