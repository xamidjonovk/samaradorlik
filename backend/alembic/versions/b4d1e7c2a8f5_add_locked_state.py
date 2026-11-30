"""add LOCKED task state for dependency gate (TASK_FLOW.md §11).

Revision ID: b4d1e7c2a8f5
Revises: a4b5c6d7e8f9
Create Date: 2026-04-30 14:00:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = "b4d1e7c2a8f5"
down_revision: Union[str, None] = "a4b5c6d7e8f9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ALTER TYPE ADD VALUE must run outside any wrapping transaction.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE taskstatus ADD VALUE IF NOT EXISTS 'LOCKED'")


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
