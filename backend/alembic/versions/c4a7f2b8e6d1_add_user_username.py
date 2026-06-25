"""add username to users

Revision ID: c4a7f2b8e6d1
Revises: d2e8f4a1b9c3
Create Date: 2026-05-01 09:00:00.000000

Adds the `username` login credential. Backfills from email local-part with a
collision suffix, enforces a unique index, and finalizes the column NOT NULL.
Email stays on the row as a contact field — it is no longer the login key.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c4a7f2b8e6d1"
down_revision: Union[str, None] = "d2e8f4a1b9c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("username", sa.String(length=64), nullable=True),
    )

    # Backfill: lowercase email local-part stripped to [a-z0-9._-]; suffix with
    # a counter (_2, _3, …) when two emails resolve to the same handle.
    op.execute(
        """
        WITH ranked AS (
            SELECT
                id,
                regexp_replace(
                    lower(split_part(email, '@', 1)),
                    '[^a-z0-9._-]',
                    '',
                    'g'
                ) AS base,
                ROW_NUMBER() OVER (
                    PARTITION BY regexp_replace(
                        lower(split_part(email, '@', 1)),
                        '[^a-z0-9._-]',
                        '',
                        'g'
                    )
                    ORDER BY created_at, id
                ) AS rn
            FROM users
        )
        UPDATE users u
        SET username = CASE
            WHEN ranked.base = '' THEN 'user_' || substr(u.id::text, 1, 8)
            WHEN ranked.rn = 1 THEN ranked.base
            ELSE ranked.base || '_' || ranked.rn
        END
        FROM ranked
        WHERE ranked.id = u.id;
        """
    )

    op.alter_column("users", "username", nullable=False)
    op.create_index("ix_users_username", "users", ["username"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "username")
