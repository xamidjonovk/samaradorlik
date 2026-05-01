"""add task_history_global_grants

Revision ID: d2e8f4a1b9c3
Revises: a4f7b3c8d1e9
Create Date: 2026-05-01 12:00:00.000000

projects-g8yb: system-wide grant table — the grantee (user UUID or role
value) can read the history of any task. Separate from per-task
task_history_grants so the unique constraint domains don't overlap.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "d2e8f4a1b9c3"
down_revision: Union[str, None] = "a4f7b3c8d1e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # `granteetype` enum already exists from the per-task grants migration;
    # reuse it instead of re-creating to avoid a duplicate-type error.
    op.create_table(
        "task_history_global_grants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "grantee_type",
            postgresql.ENUM(
                "user", "role", name="granteetype", create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("grantee_id", sa.Text(), nullable=False),
        sa.Column("granted_by", sa.UUID(), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["granted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "grantee_type",
            "grantee_id",
            name="uq_task_history_global_grants_grantee",
        ),
    )


def downgrade() -> None:
    op.drop_table("task_history_global_grants")
