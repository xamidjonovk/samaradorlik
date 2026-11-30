"""merge three divergent heads before relevance-analysis migration

Restores a single alembic head so the response-relevance columns can chain off
one tip (samaradorlik-6fo requires a single head; a fresh deploy breaks with
multiple heads). No schema changes — pure merge point.

Merges:
  - v1a000voffice03 (office view depth)
  - u3a000grp02    (seed region grp facts)
  - b5c6d7e8f9a0   (reassert districts seed)

Revision ID: c7d8e9f0a1b2
Revises: v1a000voffice03, u3a000grp02, b5c6d7e8f9a0
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op  # noqa: F401

revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = (
    "v1a000voffice03",
    "u3a000grp02",
    "b5c6d7e8f9a0",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
