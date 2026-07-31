"""merge the two remaining heads into a single head

Two merge revisions landed independently, each joining `aa01staff03` with a
different feature lineage but neither covering the other:

  * `ad1d000merge01`          — staff monitoring + AI topshiriq assistenti
    (aa01staff03, ac1c000assist03)
  * `ae01merge_staff_datareport` — staff monitoring + data reports
    (aa01staff03, ad01dreport01)

Neither is an ancestor of the other, so the history still had TWO heads and
`alembic upgrade head` — what the one-shot `db-init` compose service runs via
`scripts/init_db.py` on every deploy — aborts with:

    Multiple head revisions are present for given argument 'head'

A fresh-server deploy therefore never builds the schema and the API/workers
start against an empty database. This revision joins the two merge points so
there is exactly one head again.

Revision ID: af01merge_final_single_head
Revises: ad1d000merge01, ae01merge_staff_datareport
Create Date: 2026-07-31
"""
from __future__ import annotations


# revision identifiers, used by Alembic.
revision = "af01merge_final_single_head"
down_revision = ("ad1d000merge01", "ae01merge_staff_datareport")
branch_labels = None
depends_on = None


def upgrade() -> None:
    """No-op — a merge point carries no schema change of its own."""


def downgrade() -> None:
    """No-op — splitting back into two heads is never what you want."""
