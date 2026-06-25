"""add saved_views

Revision ID: b9d1c5a4e2f1
Revises: a8c3f1e2b4d5
Create Date: 2026-04-19 13:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "b9d1c5a4e2f1"
down_revision: Union[str, None] = "a8c3f1e2b4d5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saved_views",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "scope", "name", name="uq_saved_view_user_scope_name"),
    )
    op.create_index(
        op.f("ix_saved_views_user_id"), "saved_views", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_saved_views_scope"), "saved_views", ["scope"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_saved_views_scope"), table_name="saved_views")
    op.drop_index(op.f("ix_saved_views_user_id"), table_name="saved_views")
    op.drop_table("saved_views")
