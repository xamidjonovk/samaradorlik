"""Add departments.office_view_depth + converge migration heads.

Virtual office: a department head's office now includes the full sub-department
subtree (children, grandchildren, …), not just the directly-owned departments.
`office_view_depth` is an optional per-department cap on how many sub-levels the
head sees: NULL => unlimited (default), 0 => own dept only, N => N levels down.

This revision also merges the migration heads that had forked
(`u1a000orgtree01`, `a2b3c4d5e6f7`, `e5f6a7b8c9d0`) into a single linear head so
`alembic upgrade head` resolves cleanly.

Revision ID: v1a000voffice03
Revises: u1a000orgtree01, a2b3c4d5e6f7, e5f6a7b8c9d0
Create Date: 2026-06-29
"""
from alembic import op
from sqlalchemy import text

revision = "v1a000voffice03"
down_revision = ("u1a000orgtree01", "a2b3c4d5e6f7", "e5f6a7b8c9d0")
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("ALTER TABLE departments ADD COLUMN office_view_depth INTEGER NULL"))


def downgrade() -> None:
    conn = op.get_bind()
    conn.execute(text("ALTER TABLE departments DROP COLUMN IF EXISTS office_view_depth"))
