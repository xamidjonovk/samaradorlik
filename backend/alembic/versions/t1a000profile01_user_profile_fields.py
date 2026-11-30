"""Add self-service profile fields to users.

User accounts are still created by admins; these columns hold the fields a user
may edit about themselves: avatar image, birth date (age is derived), gender,
and contacts (telegram + structured address = district FK + free street line).
phone/email/full_name already exist on users.

Revision ID: t1a000profile01
Revises: s2a000voffice02
Create Date: 2026-06-29
"""
from alembic import op
from sqlalchemy import text

revision = "t1a000profile01"
down_revision = "s2a000voffice02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # MinIO object key (e.g. avatars/<user_id>.jpg) in MINIO_BUCKET. URL is
    # presigned on read; we never store a URL.
    conn.execute(text("ALTER TABLE users ADD COLUMN avatar_key VARCHAR(255) NULL"))
    # Store DOB, derive age on read so it never goes stale.
    conn.execute(text("ALTER TABLE users ADD COLUMN birth_date DATE NULL"))
    conn.execute(text(
        "ALTER TABLE users ADD COLUMN gender VARCHAR(10) NULL "
        "CHECK (gender IN ('male', 'female'))"
    ))
    conn.execute(text("ALTER TABLE users ADD COLUMN telegram VARCHAR(64) NULL"))
    conn.execute(text(
        "ALTER TABLE users ADD COLUMN address_district_id UUID NULL "
        "REFERENCES districts(id) ON DELETE SET NULL"
    ))
    conn.execute(text("ALTER TABLE users ADD COLUMN address_line VARCHAR(255) NULL"))

    conn.execute(text(
        "CREATE INDEX ix_users_address_district_id ON users (address_district_id)"
    ))


def downgrade() -> None:
    conn = op.get_bind()

    conn.execute(text("DROP INDEX IF EXISTS ix_users_address_district_id"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS address_line"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS address_district_id"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS telegram"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS gender"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS birth_date"))
    conn.execute(text("ALTER TABLE users DROP COLUMN IF EXISTS avatar_key"))
