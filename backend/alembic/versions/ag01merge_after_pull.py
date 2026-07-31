"""join the two merge revisions that met when origin/merged was pulled back

Both branches independently reconciled their own Alembic forks, so pulling
`origin/merged` into `fix-some-creates` left two heads that each already
believed they were "the single head":

    ad1d000merge01              — ours: staff + assistant
    af01merge_final_single_head — theirs: assistant + (staff + data reports)

They overlap rather than conflict: `af01…` already descends from
`ac1c000assist03`, the assistant head that `ad1d000merge01` also joins. Nothing
is duplicated at the schema level — the extra head is purely graph shape.

`ad1d000merge01` cannot simply be deleted: it is the revision recorded in
`alembic_version` on databases that already migrated (this one included), and
removing it would strand them on an unknown revision. So the two are joined
instead, which is the standard way out and leaves every existing database able
to move forward without manual stamping.

No DDL: `ad1d000merge01` never had any, and everything below `af01…` is
already applied by the time this runs.

Revision ID: ag01merge_after_pull
Revises: ad1d000merge01, af01merge_final_single_head
Create Date: 2026-07-31 20:15:00.000000

"""
from typing import Sequence, Union

from alembic import op  # noqa: F401 — required by the Alembic script contract
import sqlalchemy as sa  # noqa: F401


revision: str = "ag01merge_after_pull"
down_revision: Union[str, Sequence[str], None] = (
    "ad1d000merge01",
    "af01merge_final_single_head",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """History merge point only — no schema change."""


def downgrade() -> None:
    """Splitting the lineages again needs no DDL."""
