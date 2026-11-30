"""add GIN trgm indexes on users.role_description / role_description_self

Revision ID: y1a000roledesc02
Revises: w1a000roledesc01
Create Date: 2026-07-30

Step 3 of _resolve_assignees (word_similarity fuzzy match against the
free-text role descriptions) was sequential-scanning `users` — the existing
trgm GIN index (d4e5f6a7b8c9) covers full_name only. word_similarity() uses
the same gin_trgm_ops operator class as similarity(), so a plain GIN trgm
index on each description column is sufficient.
"""
from __future__ import annotations

from alembic import op


# revision identifiers, used by Alembic.
revision = "y1a000roledesc02"
down_revision = "w1a000roledesc01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # pg_trgm already enabled by d4e5f6a7b8c9, but keep this idempotent in
    # case this migration ever runs against a DB that skipped it.
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_role_description_trgm "
        "ON users USING gin (role_description gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_role_description_self_trgm "
        "ON users USING gin (role_description_self gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_role_description_self_trgm")
    op.execute("DROP INDEX IF EXISTS ix_users_role_description_trgm")
