"""User profile, complete-profile, and preferences endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.router import get_current_user
from app.auth.schemas import UpdatePreferencesRequest, UserProfileResponse
from app.auth.service import build_user_profile
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.security.crypto import encrypt_secret

router = APIRouter(prefix="/api/v1/users", tags=["users"])

FREE_LIMITS = {
    "daily_search_limit": 10,
    "daily_direct_limit": 48,
    "daily_llm_limit": 15,
    "daily_email_limit": 10,
}

PRO_LIMITS = {
    "daily_search_limit": 50,   # 5x Free
    "daily_direct_limit": 240,  # 5x Free
    "daily_llm_limit": 75,      # 5x Free
    "daily_email_limit": 50,    # 5x Free
}


@router.get("/me", response_model=UserProfileResponse)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    return await build_user_profile(db, current_user)


@router.patch("/me/preferences", response_model=UserProfileResponse)
async def update_preferences(
    body: UpdatePreferencesRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    if body.display_name is not None:
        current_user.display_name = body.display_name.strip()
    if body.email is not None:
        normalized_email = str(body.email).strip().lower()
        existing = await db.execute(
            select(User).where(
                func.lower(User.email) == normalized_email,
                User.id != current_user.id,
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise AppError(
                status=409,
                title="Email Already In Use",
                detail="This email address is already linked to another WatchBell account.",
                error_type="https://watchbell.app/errors/email-exists",
            )
        if current_user.email != normalized_email:
            current_user.email = normalized_email
            current_user.email_verified = False
    if body.timezone is not None:
        current_user.timezone = body.timezone.strip() or "UTC"
    if body.profile_prompt_dismissed is not None:
        current_user.profile_prompt_dismissed = body.profile_prompt_dismissed
    if body.clear_byok_search_key:
        current_user.byok_search_key_enc = None
    elif body.byok_search_key is not None and body.byok_search_key.strip():
        current_user.byok_search_key_enc = encrypt_secret(body.byok_search_key.strip())
    if body.clear_byok_llm_key:
        current_user.byok_llm_key_enc = None
    elif body.byok_llm_key is not None and body.byok_llm_key.strip():
        current_user.byok_llm_key_enc = encrypt_secret(body.byok_llm_key.strip())
    if body.telegram_chat_id is not None:
        current_user.telegram_chat_id = body.telegram_chat_id.strip() or None

    await db.commit()
    await db.refresh(current_user)
    return await build_user_profile(db, current_user)


@router.post("/me/upgrade", response_model=UserProfileResponse)
async def upgrade_to_pro(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Activate WatchBell Pro (Rs.49/mo, 5x limits).

    In local dev/test preview, upgrades immediately to simulate Razorpay/UPI checkout.
    """
    settings = get_settings()
    if settings.app_env == "prod":
        raise AppError(
            status=402,
            title="Payment Verification Required",
            detail="Connect Razorpay/UPI checkout webhook to complete Pro (Rs.49/mo) subscription.",
            error_type="https://watchbell.app/errors/payment-required",
        )

    current_user.plan_tier = "PRO"
    current_user.daily_search_limit = PRO_LIMITS["daily_search_limit"]
    current_user.daily_direct_limit = PRO_LIMITS["daily_direct_limit"]
    current_user.daily_llm_limit = PRO_LIMITS["daily_llm_limit"]
    current_user.daily_email_limit = PRO_LIMITS["daily_email_limit"]
    await db.commit()
    await db.refresh(current_user)
    return await build_user_profile(db, current_user)


@router.post("/me/downgrade", response_model=UserProfileResponse)
async def downgrade_to_free(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    """Return account to FREE plan (1x limits) — useful for local preview testing."""
    current_user.plan_tier = "FREE"
    current_user.daily_search_limit = FREE_LIMITS["daily_search_limit"]
    current_user.daily_direct_limit = FREE_LIMITS["daily_direct_limit"]
    current_user.daily_llm_limit = FREE_LIMITS["daily_llm_limit"]
    current_user.daily_email_limit = FREE_LIMITS["daily_email_limit"]
    await db.commit()
    await db.refresh(current_user)
    return await build_user_profile(db, current_user)
