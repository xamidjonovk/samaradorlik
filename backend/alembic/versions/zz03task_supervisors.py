"""add optional task supervisors

Revision ID: zz03task_supervisors
Revises: zz02src01
Create Date: 2026-08-13
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "zz03task_supervisors"
down_revision: Union[str, None] = "zz02src01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_supervisors",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("task_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id", "user_id", name="uq_task_supervisor"),
    )
    op.create_index("ix_task_supervisors_task_id", "task_supervisors", ["task_id"])
    op.create_index("ix_task_supervisors_user_id", "task_supervisors", ["user_id"])


def downgrade() -> None:
    op.drop_table("task_supervisors")
