"""add department_work_config and department_holiday_override

Revision ID: f2b5c9d8a3e4
Revises: e1a2b3c4d5e6
Create Date: 2026-04-20 12:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "f2b5c9d8a3e4"
down_revision: Union[str, None] = "e1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "department_work_config",
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("work_start_hour", sa.Integer(), nullable=True),
        sa.Column("work_end_hour", sa.Integer(), nullable=True),
        sa.Column("work_days", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("department_id"),
    )

    op.create_table(
        "department_holiday_override",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("department_id", sa.UUID(), nullable=False),
        sa.Column("holiday_date", sa.Date(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("add", "skip", name="deptholidayoverridekind"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"], ["departments.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "department_id",
            "holiday_date",
            "kind",
            name="uq_dept_holiday_override_dept_date_kind",
        ),
    )
    op.create_index(
        op.f("ix_department_holiday_override_department_id"),
        "department_holiday_override",
        ["department_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_department_holiday_override_department_id"),
        table_name="department_holiday_override",
    )
    op.drop_table("department_holiday_override")
    op.execute("DROP TYPE IF EXISTS deptholidayoverridekind")
    op.drop_table("department_work_config")
