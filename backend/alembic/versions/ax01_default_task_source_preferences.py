"""add default task source preferences and assistant submission origin

Revision ID: ax01defaultsource
Revises: aw05visibility
Create Date: 2026-08-19
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "ax01defaultsource"
down_revision = "aw05visibility"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("default_task_source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_users_default_task_source_id_task_sources",
        "users", "task_sources", ["default_task_source_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_users_default_task_source_id", "users", ["default_task_source_id"])

    op.add_column(
        "assistant_submissions",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_assistant_submissions_source_id_task_sources",
        "assistant_submissions", "task_sources", ["source_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_assistant_submissions_source_id", "assistant_submissions", ["source_id"])


def downgrade() -> None:
    op.drop_index("ix_assistant_submissions_source_id", table_name="assistant_submissions")
    op.drop_constraint("fk_assistant_submissions_source_id_task_sources", "assistant_submissions", type_="foreignkey")
    op.drop_column("assistant_submissions", "source_id")
    op.drop_index("ix_users_default_task_source_id", table_name="users")
    op.drop_constraint("fk_users_default_task_source_id_task_sources", "users", type_="foreignkey")
    op.drop_column("users", "default_task_source_id")
