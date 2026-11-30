"""Add AI action execution counter and canonical Why invariant.

Revision ID: aw04actionwhy
Revises: aw03problemresponse
"""

from alembic import op
import sqlalchemy as sa


revision = "aw04actionwhy"
down_revision = "aw03problemresponse"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_action_proposals",
        sa.Column("execution_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ux_problem_why_canonical_level",
        "problem_why_steps",
        ["problem_id", "level"],
        unique=True,
        postgresql_where=sa.text("is_canonical IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("ux_problem_why_canonical_level", table_name="problem_why_steps")
    op.drop_column("ai_action_proposals", "execution_attempts")
