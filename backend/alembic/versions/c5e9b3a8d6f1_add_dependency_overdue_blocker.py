"""add DEPENDENCY_OVERDUE blocker type + Blocker.source_task_id, nullable reporter_id

Revision ID: c5e9b3a8d6f1
Revises: b4d1e7c2a8f5
Create Date: 2026-04-30 13:00:00.000000

TASK_FLOW.md §6: automatic blocker raised when a parent (depends_on) task
passes its deadline. Source task linked via source_task_id so the scanner
can auto-resolve when the parent completes or its deadline is extended.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c5e9b3a8d6f1"
down_revision: Union[str, None] = "b4d1e7c2a8f5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Postgres requires ALTER TYPE ... ADD VALUE outside a transaction block;
    # alembic runs migrations transactionally so use the IF NOT EXISTS form.
    op.execute("ALTER TYPE blockertype ADD VALUE IF NOT EXISTS 'DEPENDENCY_OVERDUE'")

    op.add_column(
        "blockers",
        sa.Column("source_task_id", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_blockers_source_task_id_tasks",
        "blockers",
        "tasks",
        ["source_task_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        op.f("ix_blockers_source_task_id"),
        "blockers",
        ["source_task_id"],
        unique=False,
    )

    # System auto-blockers have no human reporter.
    op.alter_column("blockers", "reporter_id", existing_type=sa.dialects.postgresql.UUID(as_uuid=True), nullable=True)


def downgrade() -> None:
    op.alter_column("blockers", "reporter_id", existing_type=sa.dialects.postgresql.UUID(as_uuid=True), nullable=False)
    op.drop_index(op.f("ix_blockers_source_task_id"), table_name="blockers")
    op.drop_constraint("fk_blockers_source_task_id_tasks", "blockers", type_="foreignkey")
    op.drop_column("blockers", "source_task_id")
    # NOTE: cannot easily remove enum value without recreating type; left in place.
