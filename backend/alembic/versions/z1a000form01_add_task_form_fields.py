"""add task_form_fields and task_form_field_values

samaradorlik-3vu.1: Structured form-field definitions attached to a task
(task_form_fields) and per-response executor answers (task_form_field_values).

Revision ID: z1a000form01
Revises: y1a000recur01
Create Date: 2026-07-30 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "z1a000form01"
down_revision: Union[str, None] = "y1a000recur01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create the enum type first.
    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE taskformfieldtype AS ENUM ('number', 'file'); "
        "EXCEPTION WHEN duplicate_object THEN null; "
        "END $$;"
    )

    op.create_table(
        "task_form_fields",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column(
            "field_type",
            postgresql.ENUM(
                "number", "file",
                name="taskformfieldtype",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("required", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("sample_file_minio_key", sa.String(length=512), nullable=True),
        sa.Column("sample_file_name", sa.String(length=255), nullable=True),
        sa.Column("instructions", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_task_form_fields_task_id"),
        "task_form_fields",
        ["task_id"],
        unique=False,
    )

    op.create_table(
        "task_form_field_values",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("field_id", sa.UUID(), nullable=False),
        sa.Column("response_id", sa.UUID(), nullable=False),
        sa.Column("number_value", sa.Numeric(), nullable=True),
        sa.Column("file_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["field_id"], ["task_form_fields.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["file_id"], ["task_files.id"]),
        sa.ForeignKeyConstraint(["response_id"], ["task_responses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_task_form_field_values_field_id"),
        "task_form_field_values",
        ["field_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_task_form_field_values_response_id"),
        "task_form_field_values",
        ["response_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_task_form_field_values_response_id"), table_name="task_form_field_values")
    op.drop_index(op.f("ix_task_form_field_values_field_id"), table_name="task_form_field_values")
    op.drop_table("task_form_field_values")

    op.drop_index(op.f("ix_task_form_fields_task_id"), table_name="task_form_fields")
    op.drop_table("task_form_fields")

    op.execute("DROP TYPE IF EXISTS taskformfieldtype")
