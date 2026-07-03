"""admin-controllable token TTL policy (token_policy singleton) + head merge

Creates the token_policy table — a global singleton (id=1) holding
admin-editable session token lifetimes:

  * access_token_ttl_min    — access JWT lifetime, minutes  (default 60)
  * refresh_token_ttl_days  — web refresh token, days        (default 30)
  * mobile_refresh_ttl_days — mobile refresh token, days     (default 90)

Defaults mirror the env constants in app.shared.core.config.Settings so
behaviour is unchanged until an admin edits the row. The seed row is inserted
here so GET /admin/token-policy has data on a fresh deploy; the loader still
falls back to config constants if the row is ever missing.

Short-lived security tokens (bootstrap 2FA, password-change) are intentionally
NOT stored here — they remain fixed env constants.

This is ALSO a merge migration. The repo had accumulated 6 divergent alembic
heads, which breaks `alembic upgrade head` (singular) — the exact command
scripts/init_db.py runs on every deploy. This revision lists all six as its
down_revision, collapsing them back to a single head so fresh deploys apply
cleanly again. No schema changes come from the merge itself; only the
token_policy table below.

Revision ID: a8d1e2f3c4b5
Revises: a2b3c4d5e6f7, e1f2a3b4c5d6, e5f6a7b8c9d0, t1a000profile01, u1a000orgtree01, f7c3d4e5a9b1
Create Date: 2026-07-03 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "a8d1e2f3c4b5"
# Merge every outstanding head into one so `alembic upgrade head` succeeds.
down_revision: Union[str, Sequence[str], None] = ("a2b3c4d5e6f7", "e1f2a3b4c5d6", "e5f6a7b8c9d0", "t1a000profile01", "u1a000orgtree01", "f7c3d4e5a9b1")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "token_policy",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("access_token_ttl_min", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("refresh_token_ttl_days", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("mobile_refresh_ttl_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    # Seed the singleton so the admin panel has a row to read on first load.
    op.execute(
        "INSERT INTO token_policy "
        "(id, access_token_ttl_min, refresh_token_ttl_days, mobile_refresh_ttl_days) "
        "VALUES (1, 60, 30, 90) ON CONFLICT (id) DO NOTHING"
    )


def downgrade() -> None:
    op.drop_table("token_policy")
