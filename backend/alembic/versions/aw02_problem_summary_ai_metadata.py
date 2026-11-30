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
    # ``aw01aihokimlik`` already creates these columns on fresh databases.
    # Older databases may have applied aw01 before the provenance fields were
    # added, so only add a field when it is genuinely missing.  Without this
    # guard a normal upgrade fails with DuplicateColumnError on model_version.
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns("problem_summary_versions")}
    if "model_version" not in existing:
        op.add_column("problem_summary_versions", sa.Column("model_version", sa.String(length=80), nullable=True))
    if "prompt_hash" not in existing:
        op.add_column("problem_summary_versions", sa.Column("prompt_hash", sa.String(length=128), nullable=True))
    for label in ("AI_COMMAND_MESSAGE", "AI_COMMAND_INFORMATION_REQUEST"):
        op.execute(sa.text(f"ALTER TYPE notificationtype ADD VALUE IF NOT EXISTS '{label}'"))


def downgrade() -> None:
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns("problem_summary_versions")}
    if "prompt_hash" in existing:
        op.drop_column("problem_summary_versions", "prompt_hash")
    if "model_version" in existing:
        op.drop_column("problem_summary_versions", "model_version")
