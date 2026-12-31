"""Authentication service: Phone+OTP, Google OAuth, refresh rotation & profile builder."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import ChannelAvailability, UserProfileResponse, UserQuotaResponse
from app.config import get_settings
from app.errors import AppError
from app.models import OtpChallenge, RefreshToken, User, Watch
from app.providers.notify.sms import normalize_phone_e164, send_otp_sms
from app.security.crypto import generate_opaque_token, sha256_hex
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_access_token


def ensure_quota_date(user: User) -> bool:
    """Reset daily quota counters when UTC date rolls over. Returns True if reset."""
    today = datetime.now(timezone.utc).date()
    if user.quota_reset_date < today:
        user.daily_search_used = 0
        user.daily_direct_used = 0
        user.daily_llm_used = 0
        user.daily_email_used = 0
        user.quota_reset_date = today
        return True
    return False


def active_watches_limit_for(user: User) -> int:
    if user.plan_tier == "PRO":
        return 25
    if user.byok_search_key_enc or user.byok_llm_key_enc:
        return 50
    return 5


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_channel_availability(user: User) -> ChannelAvailability:
    has_email = bool(user.email and user.email.strip())
    has_phone = bool(user.phone_number and user.phone_number.strip())
    has_tg = bool(user.telegram_chat_id and user.telegram_chat_id.strip())
    return ChannelAvailability(
        in_app=True,
        email=has_email,
        email_reason=None if has_email else "Add your email in Profile to unlock email alerts",
        sms=has_phone,
        sms_reason=None if has_phone else "Verify your phone number in Profile to unlock SMS alerts",
        push=True,
        push_reason=None,
        telegram=has_tg,
        telegram_reason=None if has_tg else "Add Telegram Chat ID in Settings to unlock",
    )


async def build_user_profile(db: AsyncSession, user: User) -> UserProfileResponse:
    ensure_quota_date(user)
    count_stmt = (
        select(func.count())
        .select_from(Watch)
        .where(Watch.user_id == user.id, Watch.status == "ACTIVE")
    )
    active_count = int((await db.execute(count_stmt)).scalar_one() or 0)

    missing_fields: list[str] = []
    if not (user.email and user.email.strip()):
        missing_fields.append("email")
    if not (user.phone_number and user.phone_number.strip()):
        missing_fields.append("phone_number")
    if user.display_name.startswith("User ") or user.display_name == "WatchBell User":
        missing_fields.append("display_name")

    return UserProfileResponse(
        id=user.id,
        email=user.email,
        email_verified=user.email_verified,
        phone_number=user.phone_number,
        phone_verified=user.phone_verified,
        auth_provider=user.auth_provider,
        avatar_url=user.avatar_url,
        display_name=user.display_name,
        timezone=user.timezone,
        plan_tier=user.plan_tier,
        needs_profile_completion=bool(missing_fields) and not user.profile_prompt_dismissed,
        missing_fields=missing_fields,
        profile_prompt_dismissed=user.profile_prompt_dismissed,
        available_channels=compute_channel_availability(user),
        has_byok_search=bool(user.byok_search_key_enc),
        has_byok_llm=bool(user.byok_llm_key_enc),
        telegram_chat_id=user.telegram_chat_id,
        quota=UserQuotaResponse(
            daily_search_used=user.daily_search_used,
            daily_search_limit=user.daily_search_limit,
            daily_direct_used=user.daily_direct_used,
            daily_direct_limit=user.daily_direct_limit,
            daily_llm_used=user.daily_llm_used,
            daily_llm_limit=user.daily_llm_limit,
            daily_email_used=user.daily_email_used,
            daily_email_limit=user.daily_email_limit,
            quota_reset_date=user.quota_reset_date,
        ),
        active_watches_count=active_count,
        active_watches_limit=active_watches_limit_for(user),
        created_at=_ensure_utc(user.created_at),
    )


async def _issue_refresh_token(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
) -> str:
    settings = get_settings()
    raw = generate_opaque_token(32)
    token_row = RefreshToken(
        user_id=user_id,
        family_id=family_id or uuid.uuid4(),
        token_hash=sha256_hex(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
        user_agent=(user_agent or "")[:255] or None,
    )
    db.add(token_row)
    return raw


def _generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


async def create_and_send_otp(
    db: AsyncSession,
    *,
    raw_phone: str,
    purpose: str = "LOGIN",
) -> tuple[str, int, str, str | None]:
    """Create hashed 6-digit OTP challenge and send SMS (returns dev_otp ONLY in mock non-prod)."""
    settings = get_settings()
    try:
        phone = normalize_phone_e164(raw_phone)
    except ValueError as exc:
        raise AppError(
            status=400,
            title="Invalid Phone Number",
            detail=str(exc),
            error_type="https://watchbell.app/errors/invalid-phone",
        ) from exc

    code = _generate_otp_code()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.otp_expire_minutes)

    challenge = OtpChallenge(
        phone_number=phone,
        code_hash=sha256_hex(f"{phone}:{code}:{purpose}"),
        purpose=purpose,
        attempts=0,
        max_attempts=5,
        expires_at=now + expires_delta,
    )
    db.add(challenge)
    await db.commit()

    await send_otp_sms(to_phone=phone, code=code, expire_minutes=settings.otp_expire_minutes)
    is_mock = settings.sms_provider == "mock" and settings.app_env != "prod"
    return phone, int(expires_delta.total_seconds()), ("mock" if is_mock else "sms"), (code if is_mock else None)


async def _verify_otp_challenge(
    db: AsyncSession,
    *,
    raw_phone: str,
    code: str,
    purpose: str,
) -> str:
    try:
        phone = normalize_phone_e164(raw_phone)
    except ValueError as exc:
        raise AppError(status=400, title="Invalid Phone Number", detail=str(exc)) from exc

    stmt = (
        select(OtpChallenge)
        .where(
            OtpChallenge.phone_number == phone,
            OtpChallenge.purpose == purpose,
            OtpChallenge.consumed_at.is_(None),
        )
        .order_by(OtpChallenge.created_at.desc())
        .limit(1)
    )
    challenge = (await db.execute(stmt)).scalar_one_or_none()
    if challenge is None:
        raise AppError(
            status=400,
            title="OTP Not Found",
            detail="Request a new verification code first.",
            error_type="https://watchbell.app/errors/otp-invalid",
        )

    now = datetime.now(timezone.utc)
    if _ensure_utc(challenge.expires_at) <= now:
        raise AppError(
            status=400,
            title="OTP Expired",
            detail="This verification code has expired. Please request a new one.",
            error_type="https://watchbell.app/errors/otp-expired",
        )

    if challenge.attempts >= challenge.max_attempts:
        raise AppError(
            status=429,
            title="Too Many Attempts",
            detail="Maximum OTP attempts reached. Please request a new code.",
            error_type="https://watchbell.app/errors/otp-locked",
        )

    expected_hash = sha256_hex(f"{phone}:{code.strip()}:{purpose}")
    if not secrets.compare_digest(challenge.code_hash, expected_hash):
        challenge.attempts += 1
        await db.commit()
        raise AppError(
            status=401,
            title="Invalid OTP",
            detail="The 6-digit code you entered is incorrect.",
            error_type="https://watchbell.app/errors/otp-invalid",
        )

    challenge.consumed_at = now
    return phone


async def login_with_phone_otp(
    db: AsyncSession,
    *,
    raw_phone: str,
    code: str,
    tz: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str, bool]:
    phone = await _verify_otp_challenge(db, raw_phone=raw_phone, code=code, purpose="LOGIN")
    res = await db.execute(select(User).where(User.phone_number == phone))
    user = res.scalar_one_or_none()
    is_new_user = False

    if user is None:
        is_new_user = True
        user = User(
            phone_number=phone,
            phone_verified=True,
            email=None,
            email_verified=False,
            password_hash=None,
            auth_provider="PHONE",
            display_name=f"User {phone[-4:]}",
            timezone=tz.strip() or "UTC",
            plan_tier="FREE",
        )
        db.add(user)
        await db.flush()
    else:
        user.phone_verified = True
        ensure_quota_date(user)

    access_token, expires_in = create_access_token(
        user_id=user.id, email=user.email, plan_tier=user.plan_tier
    )
    refresh_raw = await _issue_refresh_token(db, user_id=user.id, user_agent=user_agent)
    await db.commit()
    await db.refresh(user)
    return user, access_token, expires_in, refresh_raw, is_new_user


async def link_phone_with_otp(
    db: AsyncSession,
    *,
    user: User,
    raw_phone: str,
    code: str,
) -> User:
    phone = await _verify_otp_challenge(db, raw_phone=raw_phone, code=code, purpose="LINK")
    existing = await db.execute(
        select(User).where(User.phone_number == phone, User.id != user.id)
    )
    if existing.scalar_one_or_none() is not None:
        raise AppError(
            status=409,
            title="Phone Already Linked",
            detail="This phone number is already linked to another WatchBell account.",
            error_type="https://watchbell.app/errors/phone-exists",
        )
    user.phone_number = phone
    user.phone_verified = True
    await db.commit()
    await db.refresh(user)
    return user


async def _upsert_google_user(
    db: AsyncSession,
    *,
    google_sub: str,
    email: str,
    email_verified: bool,
    display_name: str,
    avatar_url: str | None,
    tz: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str, bool]:
    normalized_email = email.strip().lower()
    res = await db.execute(select(User).where(User.google_sub == google_sub))
    user = res.scalar_one_or_none()
    is_new_user = False

    if user is None:
        email_res = await db.execute(
            select(User).where(func.lower(User.email) == normalized_email)
        )
        user = email_res.scalar_one_or_none()

    if user is None:
        is_new_user = True
        user = User(
            email=normalized_email,
            email_verified=email_verified,
            google_sub=google_sub,
            avatar_url=avatar_url,
            auth_provider="GOOGLE",
            password_hash=None,
            display_name=display_name.strip()[:100] or normalized_email.split("@")[0],
            timezone=tz.strip() or "UTC",
            plan_tier="FREE",
        )
        db.add(user)
        await db.flush()
    else:
        user.google_sub = google_sub
        if not user.email:
            user.email = normalized_email
        if email_verified:
            user.email_verified = True
        if avatar_url and not user.avatar_url:
            user.avatar_url = avatar_url
        ensure_quota_date(user)

    access_token, expires_in = create_access_token(
        user_id=user.id, email=user.email, plan_tier=user.plan_tier
    )
    refresh_raw = await _issue_refresh_token(db, user_id=user.id, user_agent=user_agent)
    await db.commit()
    await db.refresh(user)
    return user, access_token, expires_in, refresh_raw, is_new_user


async def login_with_google_id_token(
    db: AsyncSession,
    *,
    id_token: str,
    tz: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str, bool]:
    settings = get_settings()
    if not settings.google_client_id:
        raise AppError(
            status=400,
            title="Google OAuth Not Configured",
            detail="GOOGLE_CLIENT_ID is not configured on this server.",
        )

    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token},
        )
    if resp.status_code != 200:
        raise AppError(
            status=401,
            title="Invalid Google Token",
            detail="Could not verify your Google sign-in token.",
        )
    data = resp.json()
    if data.get("aud") != settings.google_client_id:
        raise AppError(
            status=401,
            title="Invalid Google Audience",
            detail="Google token audience mismatch.",
        )
    if str(data.get("email_verified")).lower() != "true":
        raise AppError(
            status=401,
            title="Unverified Google Email",
            detail="Your Google account email must be verified.",
        )

    return await _upsert_google_user(
        db,
        google_sub=str(data["sub"]),
        email=str(data["email"]),
        email_verified=True,
        display_name=str(data.get("name") or data["email"]),
        avatar_url=str(data.get("picture")) if data.get("picture") else None,
        tz=tz,
        user_agent=user_agent,
    )


async def login_with_google_dev_preview(
    db: AsyncSession,
    *,
    email: str,
    display_name: str,
    tz: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str, bool]:
    settings = get_settings()
    if settings.app_env == "prod":
        raise AppError(
            status=404,
            title="Not Found",
            detail="Dev Google sign-in is disabled in production.",
        )
    normalized = email.strip().lower()
    fake_sub = f"dev-google-{sha256_hex(normalized)[:24]}"
    return await _upsert_google_user(
        db,
        google_sub=fake_sub,
        email=normalized,
        email_verified=True,
        display_name=display_name,
        avatar_url=None,
        tz=tz,
        user_agent=user_agent,
    )


async def register_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    display_name: str,
    tz: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str]:
    normalized_email = email.strip().lower()
    existing = await db.execute(
        select(User).where(func.lower(User.email) == normalized_email)
    )
    if existing.scalar_one_or_none() is not None:
        raise AppError(
            status=409,
            title="Email Already Registered",
            detail="An account with this email address already exists.",
            error_type="https://watchbell.app/errors/email-exists",
        )

    user = User(
        email=normalized_email,
        email_verified=False,
        auth_provider="EMAIL",
        password_hash=hash_password(password),
        display_name=display_name.strip(),
        timezone=tz.strip() or "UTC",
        plan_tier="FREE",
    )
    db.add(user)
    await db.flush()

    access_token, expires_in = create_access_token(
        user_id=user.id, email=user.email, plan_tier=user.plan_tier
    )
    refresh_raw = await _issue_refresh_token(db, user_id=user.id, user_agent=user_agent)
    await db.commit()
    await db.refresh(user)
    return user, access_token, expires_in, refresh_raw


async def login_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    user_agent: str | None = None,
) -> tuple[User, str, int, str]:
    normalized_email = email.strip().lower()
    result = await db.execute(
        select(User).where(func.lower(User.email) == normalized_email)
    )
    user = result.scalar_one_or_none()
    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise AppError(
            status=401,
            title="Invalid Credentials",
            detail="Email or password is incorrect.",
            error_type="https://watchbell.app/errors/invalid-credentials",
        )

    ensure_quota_date(user)
    access_token, expires_in = create_access_token(
        user_id=user.id, email=user.email, plan_tier=user.plan_tier
    )
    refresh_raw = await _issue_refresh_token(db, user_id=user.id, user_agent=user_agent)
    await db.commit()
    await db.refresh(user)
    return user, access_token, expires_in, refresh_raw


async def rotate_refresh_token(
    db: AsyncSession,
    *,
    raw_token: str | None,
    user_agent: str | None = None,
) -> tuple[User, str, int, str]:
    """Rotate refresh token with family-scoped replay detection (Edge Case #12)."""
    if not raw_token:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Missing refresh token cookie.",
            error_type="https://watchbell.app/errors/missing-refresh",
        )

    token_hash = sha256_hex(raw_token)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    token_row = result.scalar_one_or_none()
    if token_row is None:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Invalid refresh token.",
            error_type="https://watchbell.app/errors/invalid-refresh",
        )

    now = datetime.now(timezone.utc)

    if token_row.used_at is not None:
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == token_row.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await db.commit()
        raise AppError(
            status=401,
            title="Session Revoked",
            detail="Refresh token reuse detected. All sessions in this family have been revoked.",
            error_type="https://watchbell.app/errors/refresh-reuse",
        )

    if token_row.revoked_at is not None or _ensure_utc(token_row.expires_at) <= now:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Refresh token is expired or revoked.",
            error_type="https://watchbell.app/errors/invalid-refresh",
        )

    user = await db.get(User, token_row.user_id)
    if user is None:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="User not found.",
            error_type="https://watchbell.app/errors/invalid-refresh",
        )

    token_row.used_at = now
    new_refresh_raw = await _issue_refresh_token(
        db,
        user_id=user.id,
        family_id=token_row.family_id,
        user_agent=user_agent,
    )
    ensure_quota_date(user)
    access_token, expires_in = create_access_token(
        user_id=user.id, email=user.email, plan_tier=user.plan_tier
    )
    await db.commit()
    await db.refresh(user)
    return user, access_token, expires_in, new_refresh_raw


async def revoke_refresh_token(db: AsyncSession, raw_token: str | None) -> None:
    if not raw_token:
        return
    token_hash = sha256_hex(raw_token)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    token_row = result.scalar_one_or_none()
    if token_row is not None and token_row.revoked_at is None:
        token_row.revoked_at = datetime.now(timezone.utc)
        await db.commit()
