"""add pg_trgm extension and GIN index on users.full_name

Revision ID: d4e5f6a7b8c9
Revises: c3d4e5f6a7b8
Create Date: 2026-05-12 00:00:00.000000

projects-rtzs: enables pg_trgm similarity() queries for fuzzy
assignee_name_hint → suggested_assignee_id resolution in the AI task
extractor worker.
"""
from __future__ import annotations

from alembic import op


# revision identifiers, used by Alembic.
revision = "d4e5f6a7b8c9"
down_revision = "c3d4e5f6a7b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_full_name_trgm "
        "ON users USING gin (full_name gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_full_name_trgm")
    # NOTE: pg_trgm extension is intentionally not dropped on downgrade —
    # other parts of the schema may depend on it.
