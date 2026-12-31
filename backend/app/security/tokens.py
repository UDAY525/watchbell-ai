"""JWT access token issuance and verification."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from jwt import InvalidTokenError

from app.config import get_settings
from app.errors import AppError


def create_access_token(
    *,
    user_id: uuid.UUID,
    email: str | None,
    plan_tier: str,
) -> tuple[str, int]:
    """Return (encoded_jwt, expires_in_seconds)."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    exp = now + expires_delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "email": email or "",
        "plan": plan_tier,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except InvalidTokenError as exc:
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Invalid or expired access token.",
            error_type="https://watchbell.app/errors/invalid-token",
        ) from exc

    if payload.get("typ") != "access":
        raise AppError(
            status=401,
            title="Unauthorized",
            detail="Invalid token type.",
            error_type="https://watchbell.app/errors/invalid-token",
        )
    return payload
