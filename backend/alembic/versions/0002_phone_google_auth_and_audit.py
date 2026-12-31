"""Add Phone+OTP, Google OAuth, SMS notify, and check-run source audit columns.

Revision ID: 0002_phone_google_auth_and_audit
Revises: 0001_init_schema
Create Date: 2026-12-31 00:35:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0002_phone_google_auth_and_audit"
down_revision: str | None = "0001_init_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Users: allow Phone+OTP and Google Sign-In without mandatory email/password
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL;")
    op.execute("ALTER TABLE users ALTER COLUMN password_hash DROP NOT NULL;")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS phone_number VARCHAR(20);")
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS phone_verified BOOLEAN NOT NULL DEFAULT FALSE;"
    )
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT FALSE;"
    )
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS auth_provider VARCHAR(20) NOT NULL DEFAULT 'GOOGLE';"
    )
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_sub VARCHAR(128);")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url TEXT;")
    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS profile_prompt_dismissed BOOLEAN NOT NULL DEFAULT FALSE;"
    )

    op.execute("DROP INDEX IF EXISTS uq_users_email_lower;")
    op.execute(
        "CREATE UNIQUE INDEX uq_users_email_lower ON users (LOWER(email)) WHERE email IS NOT NULL;"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_phone ON users (phone_number) WHERE phone_number IS NOT NULL;"
    )
    op.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_users_google_sub ON users (google_sub) WHERE google_sub IS NOT NULL;"
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'chk_auth_provider'
            ) THEN
                ALTER TABLE users
                ADD CONSTRAINT chk_auth_provider CHECK (auth_provider IN ('PHONE', 'GOOGLE', 'EMAIL'));
            END IF;
        END $$;
        """
    )

    # 2. OTP Challenges table (hashed 6-digit codes, 5m TTL, max 5 attempts)
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS otp_challenges (
            id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            phone_number    VARCHAR(20)  NOT NULL,
            code_hash       VARCHAR(64)  NOT NULL,
            purpose         VARCHAR(16)  NOT NULL DEFAULT 'LOGIN',
            attempts        INT          NOT NULL DEFAULT 0,
            max_attempts    INT          NOT NULL DEFAULT 5,
            expires_at      TIMESTAMPTZ  NOT NULL,
            consumed_at     TIMESTAMPTZ,
            created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
            CONSTRAINT chk_otp_purpose CHECK (purpose IN ('LOGIN', 'LINK'))
        );
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_otp_phone_created ON otp_challenges (phone_number, created_at DESC);"
    )

    # 3. Watches: add SMS notification preference
    op.execute(
        "ALTER TABLE watches ADD COLUMN IF NOT EXISTS notify_sms BOOLEAN NOT NULL DEFAULT FALSE;"
    )

    # 4. Watch check runs: store provider name and audited source snapshots JSON
    op.execute(
        "ALTER TABLE watch_check_runs ADD COLUMN IF NOT EXISTS provider_name VARCHAR(48);"
    )
    op.execute(
        "ALTER TABLE watch_check_runs ADD COLUMN IF NOT EXISTS sources_json TEXT;"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE watch_check_runs DROP COLUMN IF EXISTS sources_json;")
    op.execute("ALTER TABLE watch_check_runs DROP COLUMN IF EXISTS provider_name;")
    op.execute("ALTER TABLE watches DROP COLUMN IF EXISTS notify_sms;")
    op.execute("DROP TABLE IF EXISTS otp_challenges;")
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS chk_auth_provider;")
    op.execute("DROP INDEX IF EXISTS uq_users_google_sub;")
    op.execute("DROP INDEX IF EXISTS uq_users_phone;")
    op.execute("DROP INDEX IF EXISTS uq_users_email_lower;")
    op.execute("CREATE UNIQUE INDEX uq_users_email_lower ON users (LOWER(email));")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS profile_prompt_dismissed;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS avatar_url;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS google_sub;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS auth_provider;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS email_verified;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS phone_verified;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS phone_number;")
