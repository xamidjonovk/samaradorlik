"""telegram_link table + users.telegram_user_id

samaradorlik-47k.1 (TG-1). Nonce-token handshake storage for Telegram account
linking. `telegram_link` holds the single-use token bound to (user_id, phone);
`users.telegram_user_id` is the durable binding written on successful verify.

Chained off d8e9f0a1b2c3 — the single head at time of writing (the earlier
divergence was already resolved by the c7d8e9f0a1b2 merge revision).

Revision ID: e9f0a1b2c3d4
Revises: d8e9f0a1b2c3
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "e9f0a1b2c3d4"
down_revision: Union[str, None] = "d8e9f0a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # create_type=False: created explicitly below so the enum exists exactly
    # once even if a later downgrade/upgrade cycle re-runs this revision.
    link_status = postgresql.ENUM(
        "PENDING",
        "LINKED",
        "EXPIRED",
        "REJECTED",
        name="telegramlinkstatus",
        create_type=False,
    )
    link_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "telegram_link",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("token", sa.String(length=32), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("telegram_user_id", sa.BigInteger(), nullable=True),
        sa.Column("status", link_status, nullable=False, server_default="PENDING"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_telegram_link_token", "telegram_link", ["token"], unique=True)
    op.create_index("ix_telegram_link_user_id", "telegram_link", ["user_id"])
    op.create_index("ix_telegram_link_status", "telegram_link", ["status"])

    op.add_column("users", sa.Column("telegram_user_id", sa.BigInteger(), nullable=True))
    op.create_index(
        "ix_users_telegram_user_id", "users", ["telegram_user_id"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_users_telegram_user_id", table_name="users")
    op.drop_column("users", "telegram_user_id")

    op.drop_index("ix_telegram_link_status", table_name="telegram_link")
    op.drop_index("ix_telegram_link_user_id", table_name="telegram_link")
    op.drop_index("ix_telegram_link_token", table_name="telegram_link")
    op.drop_table("telegram_link")

    postgresql.ENUM(name="telegramlinkstatus").drop(op.get_bind(), checkfirst=True)
