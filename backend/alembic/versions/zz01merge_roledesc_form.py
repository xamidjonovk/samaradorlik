"""merge role-description and task-form-fields heads

Two feature branches landed migrations on independent lineages:

  * `y1a000roledesc02` — role-description columns + their GIN trgm indexes
    (chained off `w1a000roledesc01`).
  * `z1a000form01` — dynamic task form fields (chained off `y1a000recur01`).

Neither is an ancestor of the other, so `alembic upgrade head` (singular) —
the command `scripts/init_db.py` runs on every deploy — fails with
MultipleHeads and takes the whole backend down with it, because every service
gates on `db-init: service_completed_successfully`.

This revision has no schema of its own; it exists purely to rejoin the two
lineages so there is exactly one head again. Same pattern as
`w1a000roledesc01` and `a8d1e2f3c4b5`.

Revision ID: zz01merge_roledesc_form
Revises: y1a000roledesc02, z1a000form01
Create Date: 2026-07-30
"""
from __future__ import annotations


# revision identifiers, used by Alembic.
revision = "zz01merge_roledesc_form"
down_revision = ("y1a000roledesc02", "z1a000form01")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """No-op — a merge point carries no schema change of its own."""


def downgrade() -> None:
    """No-op — splitting back into two heads is never what you want."""
