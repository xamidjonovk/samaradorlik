"""fix reviewer role enum case

SQLAlchemy stores Python enum values by NAME (uppercase), so all existing
role enum values in Postgres are uppercase: SUPER_ADMIN, RAHBAR, etc.
The a2b3c4d5e6f7 migration added 'reviewer' (lowercase) which doesn't match.
This migration adds 'REVIEWER' (uppercase) to fix the INSERT failure.

Revision ID: j4k5l6m7n8o9
Revises: i3j4k5l6m7n8
Create Date: 2026-06-17

"""
from typing import Sequence, Union
from alembic import op

revision: str = "j4k5l6m7n8o9"
down_revision: Union[str, None] = "i3j4k5l6m7n8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ALTER TYPE cannot run inside a transaction block in Postgres.
    op.execute("ALTER TYPE role ADD VALUE IF NOT EXISTS 'REVIEWER'")


def downgrade() -> None:
    # Postgres does not support removing enum values; left as no-op.
    pass
