"""Application settings with fail-fast production validators.

Applies Section 9 lessons from day 1:
- Validates REDIS_URL starts with redis:// or rediss:// (catches Upstash REST URL paste trap
  and duplicated .upstash.io domains).
- Fails fast on placeholder or short JWT_SECRET when APP_ENV == 'prod'.
- Trims CORS origins, forbids trailing slashes and '*' when credentials are enabled.
- Normalizes Neon PostgreSQL URLs for asyncpg (drops channel_binding=require, uses ssl=require).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_PLACEHOLDER = "dev-only-change-me-please-use-at-least-32-random-bytes-in-production"


def normalize_postgres_url(raw_url: str) -> str:
    """Normalize Postgres connection URLs for SQLAlchemy asyncpg."""
    url = raw_url.strip()
    if url.startswith("sqlite"):
        return url
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and not url.startswith("postgresql+"):
        url = "postgresql+asyncpg://" + url[len("postgresql://") :]

    parsed = urlparse(url)
    if not parsed.query:
        return url

    params = parse_qsl(parsed.query, keep_blank_values=True)
    cleaned: list[tuple[str, str]] = []
    for k, v in params:
        if k.lower() == "channel_binding":
            # Drop channel_binding=require to avoid Neon + asyncpg handshake issues
            continue
        if k.lower() == "sslmode":
            # asyncpg uses 'ssl' instead of 'sslmode'
            cleaned.append(("ssl", v))
        else:
            cleaned.append((k, v))

    return urlunparse(parsed._replace(query=urlencode(cleaned)))


def validate_redis_url(raw_url: str) -> str:
    """Ensure REDIS_URL is a real Redis protocol URL (not an Upstash HTTPS REST URL)."""
    url = raw_url.strip()
    if not (url.startswith("redis://") or url.startswith("rediss://")):
        raise ValueError(
            "REDIS_URL must start with 'redis://' or 'rediss://' "
            "(do NOT paste the Upstash HTTPS REST URL)."
        )
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if ".upstash.io.upstash.io" in host:
        raise ValueError(
            f"REDIS_URL hostname contains duplicated '.upstash.io': {host}"
        )
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["dev", "test", "prod"] = "dev"
    debug: bool = True
    log_level: str = "INFO"
    port: int = 8000

    # Security
    jwt_secret: str = DEV_JWT_PLACEHOLDER
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    fernet_key: str = ""

    # Cookies
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_domain: str = ""
    refresh_cookie_name: str = "wb_refresh"

    # CORS / URLs
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"

    # Database (tiny pool for Neon serverless Postgres)
    database_url: str = "postgresql+asyncpg://watchbell:watchbell_dev@localhost:5434/watchbell"
    database_url_direct: str = ""
    db_pool_size: int = 3
    db_max_overflow: int = 2

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Providers (real production providers only — test fakes live strictly in backend/tests/)
    search_provider: Literal["gemini_grounding", "tavily", "brave", "serper"] = "gemini_grounding"
    tavily_api_key: str = ""
    brave_api_key: str = ""
    serper_api_key: str = ""
    search_monthly_limit: int = 1000

    llm_provider: Literal["gemini"] = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    llm_monthly_limit: int = 5000

    email_provider: Literal["resend"] = "resend"
    resend_api_key: str = ""
    email_from: str = "WatchBell <alerts@watchbell.app>"
    email_monthly_limit: int = 3000

    # SMS / OTP & Google OAuth
    sms_provider: Literal["twilio"] = "twilio"
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    otp_expire_minutes: int = 5
    google_client_id: str = ""

    # Razorpay billing (Rs.49/mo Pro)
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_plan_id: str = ""

    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_claims_sub: str = "mailto:alerts@watchbell.app"

    telegram_bot_token: str = ""

    # Worker
    worker_enabled: bool = True
    worker_poll_interval_sec: int = 10
    worker_batch_size: int = 10
    worker_lease_sec: int = 120
    cleanup_interval_sec: int = 300

    # Cost shield
    circuit_breaker_threshold: float = Field(default=0.80, gt=0.0, le=1.0)
    action_token_expire_hours: int = 168  # 7 days
    sse_ticket_ttl_sec: int = 30
    max_fetch_bytes: int = 2 * 1024 * 1024  # 2 MB hard cap

    @field_validator("database_url", "database_url_direct")
    @classmethod
    def _normalize_db(cls, v: str) -> str:
        if not v:
            return v
        return normalize_postgres_url(v)

    @field_validator("redis_url")
    @classmethod
    def _check_redis(cls, v: str) -> str:
        return validate_redis_url(v)

    @property
    def cors_origin_list(self) -> list[str]:
        origins: list[str] = []
        for raw in self.cors_origins.split(","):
            origin = raw.strip().rstrip("/")
            if not origin:
                continue
            if origin == "*":
                raise ValueError(
                    "CORS_ORIGINS must not contain '*' when allow_credentials=True."
                )
            origins.append(origin)
        return origins

    @model_validator(mode="after")
    def _validate_prod_safety(self) -> Settings:
        # Validate CORS list eagerly
        _ = self.cors_origin_list

        if self.app_env == "prod":
            secret = self.jwt_secret.strip()
            if not secret or secret == DEV_JWT_PLACEHOLDER or "change-me" in secret.lower():
                raise ValueError(
                    "JWT_SECRET must be set to a secure random value in production (APP_ENV=prod)."
                )
            if len(secret.encode("utf-8")) < 32:
                raise ValueError(
                    "JWT_SECRET must be at least 32 bytes long in production."
                )
            if self.cookie_samesite == "none" and not self.cookie_secure:
                raise ValueError(
                    "COOKIE_SECURE must be true when COOKIE_SAMESITE=none."
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
