"""add TELEGRAM notification channel

samaradorlik-0z6.1 (TGP2-1). Telegram becomes a delivery channel alongside
IN_APP / PUSH / EMAIL / SMS so notification_preferences rows can target it and
the sender can fan out to linked users.

The enum labels in Postgres are the member NAMES (IN_APP, PUSH, ...), not the
`.value` strings — SQLAlchemy's SAEnum was declared without values_callable
for this type, so the new member is added as 'TELEGRAM'.

Chained off f1a2b3c4d5e6 — the single head at time of writing.

Revision ID: a3b4c5d6e7f8
Revises: f1a2b3c4d5e6
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op


revision: str = "a3b4c5d6e7f8"
down_revision: Union[str, None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE notificationchannel ADD VALUE IF NOT EXISTS 'TELEGRAM'")


def downgrade() -> None:
    # Postgres cannot drop individual enum values. Harmless to leave.
    pass
