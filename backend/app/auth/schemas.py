"""Pydantic schemas for Phone+OTP, Google Sign-In, legacy auth, and user profile."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=100)
    timezone: str = Field(default="UTC", max_length=64)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class SendOtpRequest(BaseModel):
    phone_number: str = Field(min_length=8, max_length=24)


class SendOtpResponse(BaseModel):
    phone_number: str
    expires_in_sec: int
    delivery: str  # "sms" | "mock"
    dev_otp: str | None = None


class VerifyOtpRequest(BaseModel):
    phone_number: str = Field(min_length=8, max_length=24)
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")
    timezone: str = Field(default="UTC", max_length=64)


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=10)
    timezone: str = Field(default="UTC", max_length=64)


class GoogleDevAuthRequest(BaseModel):
    email: EmailStr
    display_name: str = Field(min_length=1, max_length=100)
    timezone: str = Field(default="UTC", max_length=64)


class AuthConfigResponse(BaseModel):
    google_client_id: str | None
    google_dev_enabled: bool
    sms_mode: str  # "mock" | "live"
    search_provider: str
    llm_provider: str
    email_provider: str


class ChannelAvailability(BaseModel):
    in_app: bool = True
    email: bool
    email_reason: str | None = None
    sms: bool
    sms_reason: str | None = None
    push: bool = True
    push_reason: str | None = None
    telegram: bool
    telegram_reason: str | None = None


class UserQuotaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    daily_search_used: int
    daily_search_limit: int
    daily_direct_used: int
    daily_direct_limit: int
    daily_llm_used: int
    daily_llm_limit: int
    daily_email_used: int
    daily_email_limit: int
    quota_reset_date: date


class UserProfileResponse(BaseModel):
    id: uuid.UUID
    email: str | None
    email_verified: bool
    phone_number: str | None
    phone_verified: bool
    auth_provider: str
    avatar_url: str | None
    display_name: str
    timezone: str
    plan_tier: str
    needs_profile_completion: bool
    missing_fields: list[str]
    profile_prompt_dismissed: bool
    available_channels: ChannelAvailability
    has_byok_search: bool
    has_byok_llm: bool
    telegram_chat_id: str | None
    quota: UserQuotaResponse
    active_watches_count: int = 0
    active_watches_limit: int = 5
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    is_new_user: bool = False
    user: UserProfileResponse


class UpdatePreferencesRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    timezone: str | None = Field(default=None, max_length=64)
    profile_prompt_dismissed: bool | None = None
    byok_search_key: str | None = Field(default=None, max_length=256)
    byok_llm_key: str | None = Field(default=None, max_length=256)
    clear_byok_search_key: bool = False
    clear_byok_llm_key: bool = False
    telegram_chat_id: str | None = Field(default=None, max_length=64)
