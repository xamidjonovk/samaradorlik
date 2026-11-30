"""Make task-response problem creation idempotent.

Revision ID: aw03problemresponse
Revises: aw02problemsummary
"""

from alembic import op
import sqlalchemy as sa


revision = "aw03problemresponse"
down_revision = "aw02problemsummary"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ux_problem_case_linked_response",
        "problem_cases",
        ["linked_response_id"],
        unique=True,
        postgresql_where=sa.text("linked_response_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ux_problem_case_linked_response", table_name="problem_cases")
