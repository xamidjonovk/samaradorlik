"""user role description columns + merge open heads

Adds users.role_description (admin-owned) and users.role_description_self
(user-owned). Also merges the two heads that were open at the time this was
written, restoring the project's single-head invariant.

Revision ID: w1a000roledesc01
Revises: b5c6d7e8f9a0, a3b4c5d6e7f8
Create Date: 2026-07-30
"""
from alembic import op
import sqlalchemy as sa

revision = "w1a000roledesc01"
# Multi-parent merge — same pattern as a8d1e2f3c4b5 and v1a000voffice03.
down_revision = ("b5c6d7e8f9a0", "a3b4c5d6e7f8")
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("role_description", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("role_description_self", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "role_description_self")
    op.drop_column("users", "role_description")
