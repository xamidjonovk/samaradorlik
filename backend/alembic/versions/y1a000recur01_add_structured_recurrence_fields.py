"""add structured recurrence fields

samaradorlik-5ti.1: Structured columns added to task_recurrences to support
kunlik/haftalik/oylik/choraklik recurrence types without raw cron input.
All new columns are nullable so legacy raw-cron rows are completely unaffected.

Merges two previously divergent heads: a3b4c5d6e7f8 and b5c6d7e8f9a0.

Revision ID: y1a000recur01
Revises: a3b4c5d6e7f8, b5c6d7e8f9a0
Create Date: 2026-07-30 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "y1a000recur01"
down_revision: Union[str, tuple, None] = ("a3b4c5d6e7f8", "b5c6d7e8f9a0")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create the PostgreSQL enum type first. Postgres has no "CREATE TYPE IF
    # NOT EXISTS" — DO block + duplicate_object catch is the standard idiom
    # to keep this idempotent if the type somehow already exists.
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE recurrencetype AS ENUM ('daily', 'weekly', 'monthly', 'quarterly'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )

    op.add_column(
        "task_recurrences",
        sa.Column(
            "recurrence_type",
            postgresql.ENUM(
                "daily", "weekly", "monthly", "quarterly",
                name="recurrencetype",
                create_type=False,  # already created above
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "task_recurrences",
        sa.Column("time_of_day", sa.Time(), nullable=True),
    )
    op.add_column(
        "task_recurrences",
        sa.Column("day_of_week", sa.Integer(), nullable=True),
    )
    op.add_column(
        "task_recurrences",
        sa.Column("day_of_month", sa.Integer(), nullable=True),
    )
    op.add_column(
        "task_recurrences",
        sa.Column(
            "quarter_start_month",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("task_recurrences", "quarter_start_month")
    op.drop_column("task_recurrences", "day_of_month")
    op.drop_column("task_recurrences", "day_of_week")
    op.drop_column("task_recurrences", "time_of_day")
    op.drop_column("task_recurrences", "recurrence_type")
    op.execute("DROP TYPE IF EXISTS recurrencetype")
