"""add chronological human-readable task numbers

Revision ID: ay01tasknumbers
Revises: ax01defaultsource
Create Date: 2026-08-19
"""

from alembic import op
import sqlalchemy as sa


revision = "ay01tasknumbers"
down_revision = "ax01defaultsource"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("CREATE SEQUENCE task_number_seq START WITH 1 INCREMENT BY 1"))
    op.add_column("tasks", sa.Column("number", sa.BigInteger(), nullable=True))

    # Mavjud topshiriqlar: eng eski created_at birinchi. Bir xil timestamp
    # bo'lsa UUID deterministik tie-breaker bo'ladi.
    op.execute(
        sa.text(
            """
            WITH ordered AS (
                SELECT
                    id,
                    row_number() OVER (
                        ORDER BY created_at ASC NULLS FIRST, id ASC
                    )::bigint AS task_number
                FROM tasks
            )
            UPDATE tasks
            SET number = ordered.task_number
            FROM ordered
            WHERE tasks.id = ordered.id
            """
        )
    )
    op.execute(
        sa.text(
            """
            SELECT setval(
                'task_number_seq',
                COALESCE((SELECT MAX(number) FROM tasks), 0) + 1,
                false
            )
            """
        )
    )
    op.alter_column(
        "tasks",
        "number",
        existing_type=sa.BigInteger(),
        nullable=False,
        server_default=sa.text("nextval('task_number_seq'::regclass)"),
    )
    op.create_index("ix_tasks_number", "tasks", ["number"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_tasks_number", table_name="tasks")
    op.drop_column("tasks", "number")
    op.execute(sa.text("DROP SEQUENCE task_number_seq"))
