"""Add AI provenance metadata to problem summary versions.

Revision ID: aw02problemsummary
Revises: aw01aihokimlik
"""

from alembic import op
import sqlalchemy as sa


revision = "aw02problemsummary"
down_revision = "aw01aihokimlik"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("problem_summary_versions", sa.Column("model_version", sa.String(length=80), nullable=True))
    op.add_column("problem_summary_versions", sa.Column("prompt_hash", sa.String(length=128), nullable=True))
    for label in ("AI_COMMAND_MESSAGE", "AI_COMMAND_INFORMATION_REQUEST"):
        op.execute(sa.text(f"ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS '{label}'"))


def downgrade() -> None:
    op.drop_column("problem_summary_versions", "prompt_hash")
    op.drop_column("problem_summary_versions", "model_version")
