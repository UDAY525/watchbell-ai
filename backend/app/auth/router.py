"""Authentication FastAPI router: Phone+OTP, Google Sign-In, link-phone, and refresh."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import (
    AuthConfigResponse,
    AuthResponse,
    GoogleAuthRequest,
    GoogleDevAuthRequest,
    LoginRequest,
    RegisterRequest,
    SendOtpRequest,
    SendOtpResponse,
    UserProfileResponse,
    VerifyOtpRequest,
)
from app.auth.service import (
    build_user_profile,
    create_and_send_otp,
    ensure_quota_date,
    link_phone_with_otp,
    login_user,
    login_with_google_dev_preview,
    login_with_google_id_token,
    login_with_phone_otp,
    register_user,
    revoke_refresh_token,
    rotate_refresh_token,
)
from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.redis_client import get_redis
from app.security.rate_limit import enforce_rate_limit
from app.security.tokens import decode_access_token

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_bearer_scheme = HTTPBearer(auto_error=False)


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain or None,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/v1/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=settings.cookie_domain or None,
        path="/api/v1/auth",
    )


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Missing Bearer access token.",
            error_type="https://watchbell.app/errors/missing-token",
        )
    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload["sub"]))
    except (ValueError, KeyError) as exc:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Malformed token subject.",
            error_type="https://watchbell.app/errors/invalid-token",
        ) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Authenticated user no longer exists.",
            error_type="https://watchbell.app/errors/invalid-token",
        )
    if ensure_quota_date(user):
        await db.commit()
    return user


@router.get("/config", response_model=AuthConfigResponse)
async def get_auth_config() -> AuthConfigResponse:
    settings = get_settings()
    return AuthConfigResponse(
        google_client_id=settings.google_client_id or None,
        google_dev_enabled=settings.app_env != "prod" and not settings.google_client_id,
        sms_mode="live" if settings.sms_provider != "mock" else "mock",
        search_provider=settings.search_provider,
        llm_provider=settings.llm_provider,
        email_provider=settings.email_provider,
    )


@router.post("/phone/send-otp", response_model=SendOtpResponse)
async def send_phone_otp(
    body: SendOtpRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> SendOtpResponse:
    try:
        redis = get_redis()
    except Exception:
        redis = None
    await enforce_rate_limit(
        redis,
        key=f"rl:otp:send:{_client_ip(request)}",
        limit=10,
        window_sec=300,
        detail="Too many OTP requests. Please wait a few minutes.",
    )
    phone, expires_in_sec, delivery, dev_otp = await create_and_send_otp(
        db, raw_phone=body.phone_number, purpose="LOGIN"
    )
    return SendOtpResponse(
        phone_number=phone,
        expires_in_sec=expires_in_sec,
        delivery=delivery,
        dev_otp=dev_otp,
    )


@router.post("/phone/verify-otp", response_model=AuthResponse)
async def verify_phone_otp(
    body: VerifyOtpRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, expires_in, refresh_raw, is_new = await login_with_phone_otp(
        db,
        raw_phone=body.phone_number,
        code=body.code,
        tz=body.timezone,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_raw)
    profile = await build_user_profile(db, user)
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        is_new_user=is_new,
        user=profile,
    )


@router.post("/phone/link-send-otp", response_model=SendOtpResponse)
async def send_link_phone_otp(
    body: SendOtpRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SendOtpResponse:
    phone, expires_in_sec, delivery, dev_otp = await create_and_send_otp(
        db, raw_phone=body.phone_number, purpose="LINK"
    )
    return SendOtpResponse(
        phone_number=phone,
        expires_in_sec=expires_in_sec,
        delivery=delivery,
        dev_otp=dev_otp,
    )


@router.post("/phone/link-verify-otp", response_model=UserProfileResponse)
async def verify_link_phone_otp(
    body: VerifyOtpRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    updated = await link_phone_with_otp(
        db,
        user=current_user,
        raw_phone=body.phone_number,
        code=body.code,
    )
    return await build_user_profile(db, updated)


@router.post("/google", response_model=AuthResponse)
async def google_sign_in(
    body: GoogleAuthRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, expires_in, refresh_raw, is_new = await login_with_google_id_token(
        db,
        id_token=body.id_token,
        tz=body.timezone,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_raw)
    profile = await build_user_profile(db, user)
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        is_new_user=is_new,
        user=profile,
    )


@router.post("/google/dev", response_model=AuthResponse)
async def google_dev_sign_in(
    body: GoogleDevAuthRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, expires_in, refresh_raw, is_new = await login_with_google_dev_preview(
        db,
        email=str(body.email),
        display_name=body.display_name,
        tz=body.timezone,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_raw)
    profile = await build_user_profile(db, user)
    return AuthResponse(
        access_token=access_token,
        expires_in=expires_in,
        is_new_user=is_new,
        user=profile,
    )


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    try:
        redis = get_redis()
    except Exception:
        redis = None
    await enforce_rate_limit(
        redis,
        key=f"rl:auth:register:{_client_ip(request)}",
        limit=10,
        window_sec=300,
        detail="Too many registration attempts. Please wait a few minutes.",
    )
    user, access_token, expires_in, refresh_raw = await register_user(
        db,
        email=str(body.email),
        password=body.password,
        display_name=body.display_name,
        tz=body.timezone,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_raw)
    profile = await build_user_profile(db, user)
    return AuthResponse(access_token=access_token, expires_in=expires_in, user=profile)


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    try:
        redis = get_redis()
    except Exception:
        redis = None
    await enforce_rate_limit(
        redis,
        key=f"rl:auth:login:{_client_ip(request)}",
        limit=20,
        window_sec=300,
        detail="Too many login attempts. Please wait a few minutes.",
    )
    user, access_token, expires_in, refresh_raw = await login_user(
        db,
        email=str(body.email),
        password=body.password,
        user_agent=request.headers.get("user-agent"),
    )
    _set_refresh_cookie(response, refresh_raw)
    profile = await build_user_profile(db, user)
    return AuthResponse(access_token=access_token, expires_in=expires_in, user=profile)


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    try:
        user, access_token, expires_in, new_refresh = await rotate_refresh_token(
            db,
            raw_token=raw_cookie,
            user_agent=request.headers.get("user-agent"),
        )
    except AppError:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, new_refresh)
    profile = await build_user_profile(db, user)
    return AuthResponse(access_token=access_token, expires_in=expires_in, user=profile)


@router.post("/logout", status_code=204)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> None:
    settings = get_settings()
    raw_cookie = request.cookies.get(settings.refresh_cookie_name)
    await revoke_refresh_token(db, raw_cookie)
    _clear_refresh_cookie(response)
