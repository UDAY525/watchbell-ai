"""Web Push (VAPID) subscription endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.router import get_current_user
from app.config import get_settings
from app.db import get_db
from app.models import PushSubscription, User

router = APIRouter(prefix="/api/v1/push", tags=["push"])


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=1)
    auth: str = Field(min_length=1)


class PushSubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    keys: PushKeys


class PushSubscribeResponse(BaseModel):
    status: str
    vapid_public_key: str | None


@router.get("/vapid-public-key")
async def get_vapid_key() -> dict[str, str]:
    settings = get_settings()
    return {"public_key": settings.vapid_public_key}


@router.post("/subscribe", response_model=PushSubscribeResponse, status_code=201)
async def subscribe_push(
    body: PushSubscribeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PushSubscribeResponse:
    stmt = select(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        existing.user_id = current_user.id
        existing.p256dh_key = body.keys.p256dh
        existing.auth_key = body.keys.auth
    else:
        db.add(
            PushSubscription(
                user_id=current_user.id,
                endpoint=body.endpoint,
                p256dh_key=body.keys.p256dh,
                auth_key=body.keys.auth,
            )
        )
    await db.commit()
    settings = get_settings()
    return PushSubscribeResponse(
        status="subscribed",
        vapid_public_key=settings.vapid_public_key or None,
    )
