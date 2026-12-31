"""Initial WatchBell PostgreSQL schema.

Revision ID: 0001_init_schema
Revises:
Create Date: 2026-12-30 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0001_init_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto";')

    # 1. Users & Daily Quotas
    op.execute(
        """
        CREATE TABLE users (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            email                   VARCHAR(255) NOT NULL,
            password_hash           VARCHAR(255) NOT NULL,
            display_name            VARCHAR(100) NOT NULL,
            timezone                VARCHAR(64)  NOT NULL DEFAULT 'UTC',
            plan_tier               VARCHAR(20)  NOT NULL DEFAULT 'FREE',
            daily_search_used       INT          NOT NULL DEFAULT 0,
            daily_search_limit      INT          NOT NULL DEFAULT 10,
            daily_direct_used       INT          NOT NULL DEFAULT 0,
            daily_direct_limit      INT          NOT NULL DEFAULT 48,
            daily_llm_used          INT          NOT NULL DEFAULT 0,
            daily_llm_limit         INT          NOT NULL DEFAULT 15,
            daily_email_used        INT          NOT NULL DEFAULT 0,
            daily_email_limit       INT          NOT NULL DEFAULT 10,
            quota_reset_date        DATE         NOT NULL DEFAULT CURRENT_DATE,
            byok_search_key_enc     TEXT,
            byok_llm_key_enc        TEXT,
            telegram_chat_id        VARCHAR(64),
            created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_plan_tier CHECK (plan_tier IN ('FREE', 'PRO'))
        );
        """
    )
    op.execute("CREATE UNIQUE INDEX uq_users_email_lower ON users (LOWER(email));")

    # 2. Refresh Tokens (Rotation + Family Reuse Detection)
    op.execute(
        """
        CREATE TABLE refresh_tokens (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            family_id               UUID         NOT NULL,
            token_hash              VARCHAR(64)  NOT NULL UNIQUE,
            expires_at              TIMESTAMPTZ  NOT NULL,
            used_at                 TIMESTAMPTZ,
            revoked_at              TIMESTAMPTZ,
            user_agent              VARCHAR(255),
            created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW()
        );
        """
    )
    op.execute("CREATE INDEX idx_refresh_family ON refresh_tokens (family_id);")

    # 3. Watches (Scheduled Event Monitors)
    op.execute(
        """
        CREATE TABLE watches (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title                   VARCHAR(160) NOT NULL,
            user_prompt             TEXT         NOT NULL,
            source_type             VARCHAR(20)  NOT NULL DEFAULT 'WEB_SEARCH',
            search_query            VARCHAR(300),
            target_url              TEXT,
            condition_text          TEXT         NOT NULL,
            category                VARCHAR(32)  NOT NULL DEFAULT 'GENERAL',
            status                  VARCHAR(20)  NOT NULL DEFAULT 'ACTIVE',
            mode                    VARCHAR(20)  NOT NULL DEFAULT 'ONE_SHOT',
            check_interval_sec      INT          NOT NULL,
            freshness_window_hrs    INT          NOT NULL DEFAULT 24,
            confidence_threshold    NUMERIC(3,2) NOT NULL DEFAULT 0.80,
            cooldown_sec            INT          NOT NULL DEFAULT 3600,
            notify_email            BOOLEAN      NOT NULL DEFAULT TRUE,
            notify_push             BOOLEAN      NOT NULL DEFAULT TRUE,
            notify_in_app           BOOLEAN      NOT NULL DEFAULT TRUE,
            notify_telegram         BOOLEAN      NOT NULL DEFAULT FALSE,
            last_etag               VARCHAR(255),
            last_modified_hdr       VARCHAR(255),
            checks_run              INT          NOT NULL DEFAULT 0,
            consecutive_errors      INT          NOT NULL DEFAULT 0,
            next_check_at           TIMESTAMPTZ  NOT NULL,
            last_checked_at         TIMESTAMPTZ,
            last_triggered_at       TIMESTAMPTZ,
            cooldown_until          TIMESTAMPTZ,
            expires_at              TIMESTAMPTZ  NOT NULL,
            locked_until            TIMESTAMPTZ,
            created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_source_type CHECK (source_type IN ('WEB_SEARCH','RSS_FEED','DIRECT_URL')),
            CONSTRAINT chk_status      CHECK (status IN ('ACTIVE','PAUSED','TRIGGERED','EXPIRED','ARCHIVED','ERROR')),
            CONSTRAINT chk_mode        CHECK (mode IN ('ONE_SHOT','RECURRING')),
            CONSTRAINT chk_category    CHECK (category IN ('SPORTS','EXAMS','NEWS','MEETINGS','PRICE','GENERAL')),
            CONSTRAINT chk_interval    CHECK (check_interval_sec BETWEEN 60 AND 604800),
            CONSTRAINT chk_conf        CHECK (confidence_threshold BETWEEN 0.50 AND 0.99)
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_watches_due ON watches (next_check_at) WHERE status = 'ACTIVE';"
    )
    op.execute("CREATE INDEX idx_watches_user ON watches (user_id, created_at DESC);")

    # 4. Seen Source Fingerprints (Zero-LLM Dedup Gate)
    op.execute(
        """
        CREATE TABLE watch_seen_sources (
            watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            content_hash            VARCHAR(64)  NOT NULL,
            source_url              TEXT         NOT NULL,
            first_seen_at           TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            PRIMARY KEY (watch_id, content_hash)
        );
        """
    )

    # 5. Check Audit Log (Transparent Per-Watch Timeline)
    op.execute(
        """
        CREATE TABLE watch_check_runs (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            outcome                 VARCHAR(24)  NOT NULL,
            sources_fetched         INT          NOT NULL DEFAULT 0,
            new_sources_count       INT          NOT NULL DEFAULT 0,
            cache_hit               BOOLEAN      NOT NULL DEFAULT FALSE,
            llm_invoked             BOOLEAN      NOT NULL DEFAULT FALSE,
            confidence              NUMERIC(3,2),
            note                    TEXT,
            duration_ms             INT          NOT NULL DEFAULT 0,
            checked_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_outcome CHECK (
                outcome IN ('NO_RESULTS','NO_CHANGE','NO_MATCH','MATCHED','CACHE_HIT','ERROR','QUOTA_SKIPPED')
            )
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_runs_watch ON watch_check_runs (watch_id, checked_at DESC);"
    )

    # 6. Triggered Alerts (Evidence + Signed One-Click Action Link)
    op.execute(
        """
        CREATE TABLE watch_alerts (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            watch_id                UUID         NOT NULL REFERENCES watches(id) ON DELETE CASCADE,
            user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            headline                VARCHAR(240) NOT NULL,
            summary                 TEXT         NOT NULL,
            evidence_quote          TEXT         NOT NULL,
            source_url              TEXT         NOT NULL,
            confidence              NUMERIC(3,2) NOT NULL,
            watch_closed            BOOLEAN      NOT NULL DEFAULT TRUE,
            action_token_hash       VARCHAR(64)  UNIQUE,
            action_expires_at       TIMESTAMPTZ,
            user_action             VARCHAR(20),
            acknowledged_at         TIMESTAMPTZ,
            triggered_at            TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_user_action CHECK (user_action IS NULL OR user_action IN ('KEEP_WATCHING','DISMISSED'))
        );
        """
    )
    op.execute(
        "CREATE INDEX idx_alerts_user ON watch_alerts (user_id, triggered_at DESC);"
    )

    # 7. Web Push Subscriptions (VAPID)
    op.execute(
        """
        CREATE TABLE push_subscriptions (
            id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id                 UUID         NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            endpoint                TEXT         NOT NULL UNIQUE,
            p256dh_key              TEXT         NOT NULL,
            auth_key                TEXT         NOT NULL,
            created_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW()
        );
        """
    )

    # 8. Global Monthly Provider Usage Counter (Circuit Breaker)
    op.execute(
        """
        CREATE TABLE provider_usage_monthly (
            month_key               VARCHAR(7)   NOT NULL,
            provider_name           VARCHAR(32)  NOT NULL,
            request_count           INT          NOT NULL DEFAULT 0,
            monthly_limit           INT          NOT NULL,
            updated_at              TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            PRIMARY KEY (month_key, provider_name)
        );
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS provider_usage_monthly;")
    op.execute("DROP TABLE IF EXISTS push_subscriptions;")
    op.execute("DROP TABLE IF EXISTS watch_alerts;")
    op.execute("DROP TABLE IF EXISTS watch_check_runs;")
    op.execute("DROP TABLE IF EXISTS watch_seen_sources;")
    op.execute("DROP TABLE IF EXISTS watches;")
    op.execute("DROP TABLE IF EXISTS refresh_tokens;")
    op.execute("DROP TABLE IF EXISTS users;")
