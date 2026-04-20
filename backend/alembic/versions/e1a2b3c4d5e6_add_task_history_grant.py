"""add task_history_grant

Revision ID: e1a2b3c4d5e6
Revises: d4f8a1c6e2b7
Create Date: 2026-04-20 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "e1a2b3c4d5e6"
down_revision: Union[str, None] = "d4f8a1c6e2b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_history_grants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column(
            "grantee_type",
            sa.Enum("user", "role", name="granteetype"),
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
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["granted_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "task_id",
            "grantee_type",
            "grantee_id",
            name="uq_task_history_grants_task_grantee",
        ),
    )
    op.create_index(
        op.f("ix_task_history_grants_task_id"),
        "task_history_grants",
        ["task_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_task_history_grants_task_id"),
        table_name="task_history_grants",
    )
    op.drop_table("task_history_grants")
    op.execute("DROP TYPE IF EXISTS granteetype")
