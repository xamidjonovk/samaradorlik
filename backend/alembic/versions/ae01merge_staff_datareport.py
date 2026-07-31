"""merge staff-monitoring and data-reports heads

Two feature branches landed migrations on independent lineages, both chained
off `ab01jobtitle01`:

  * `aa01staff03` — staff monitoring (aa01staff01 permission, aa01staff02
    User.manager_id, aa01staff03 activity_weights).
  * `ad01dreport01` — AI-analysed Excel dashboard reports (ac01source01 task
    sources, ad01dreport01 data_reports/data_report_versions).

Neither is an ancestor of the other, so `alembic upgrade head` (singular) —
the command `scripts/init_db.py` runs on every deploy — fails with
MultipleHeads. Same pattern as `zz01merge_roledesc_form`.

Revision ID: ae01merge_staff_datareport
Revises: aa01staff03, ad01dreport01
Create Date: 2026-07-31
"""
from __future__ import annotations


# revision identifiers, used by Alembic.
revision = "ae01merge_staff_datareport"
down_revision = ("aa01staff03", "ad01dreport01")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """No-op — a merge point carries no schema change of its own."""


def downgrade() -> None:
    """No-op — splitting back into two heads is never what you want."""
