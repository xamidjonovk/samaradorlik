"""add task_sources catalogue + tasks.source_id

Admin-maintained origin catalogue for tasks. `tasks.source_id` is nullable —
existing rows keep NULL and the create form exposes it as an optional dropdown.

Revision ID: ac01source01
Revises: ab01jobtitle01
Create Date: 2026-07-31 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "ac01source01"
down_revision: Union[str, None] = "ab01jobtitle01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "task_sources",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_task_sources_name"),
    )
    # The service rejects duplicates case-insensitively; without a functional
    # index two concurrent creates of "Murojaat"/"murojaat" would both pass the
    # pre-check and both commit.
    op.execute(
        "CREATE UNIQUE INDEX uq_task_sources_name_lower "
        "ON task_sources (lower(name))"
    )

    op.add_column("tasks", sa.Column("source_id", sa.UUID(), nullable=True))
    op.create_index(op.f("ix_tasks_source_id"), "tasks", ["source_id"], unique=False)
    op.create_foreign_key(
        "fk_tasks_source_id_task_sources",
        "tasks",
        "task_sources",
        ["source_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint("fk_tasks_source_id_task_sources", "tasks", type_="foreignkey")
    op.drop_index(op.f("ix_tasks_source_id"), table_name="tasks")
    op.drop_column("tasks", "source_id")
    op.execute("DROP INDEX IF EXISTS uq_task_sources_name_lower")
    op.drop_table("task_sources")
