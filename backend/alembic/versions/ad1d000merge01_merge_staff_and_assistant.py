"""merge the staff and assistant migration branches

Merging `origin/merged` into `fix-some-creates` brought two independent
Alembic lineages together, so the history had TWO heads:

    aa01staff03      — staff monitoring / activity weights (origin/merged)
    ac1c000assist03  — AI topshiriq assistenti (fix-some-creates)

With more than one head `alembic upgrade head` refuses to run:

    Multiple head revisions are present for given argument 'head'

This revision only joins the two lineages. It creates, alters and drops
NOTHING — both branches touch disjoint tables, so there is no schema to
reconcile, only history.

Revision ID: ad1d000merge01
Revises: aa01staff03, ac1c000assist03
Create Date: 2026-07-31 17:45:00.000000

"""
from typing import Sequence, Union

from alembic import op  # noqa: F401 — required by the Alembic script contract
import sqlalchemy as sa  # noqa: F401


revision: str = "ad1d000merge01"
down_revision: Union[str, Sequence[str], None] = ("aa01staff03", "ac1c000assist03")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """No schema change — this is a history merge point only."""


def downgrade() -> None:
    """No schema change — splitting the lineages again needs no DDL."""
