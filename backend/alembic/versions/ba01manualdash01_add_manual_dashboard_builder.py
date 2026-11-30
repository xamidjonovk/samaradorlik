"""qo'lda quriladigan dashboard: template_fingerprint, confirmed_at, drift

Qo'lda (katakcha tanlash orqali) quriladigan dashboard yo'li uchun uchta
ustun. Hammasi NULL bo'lishi mumkin va `prompt_text` o'z joyida qoladi —
mavjud LLM yo'li o'zgarishsiz ishlayveradi, yangi ustunlar esa faqat yangi
yo'lda to'ldiriladi.

Revision ID: ba01manualdash01
Revises: az01langgraphcouncil
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "ba01manualdash01"
down_revision = "az01langgraphcouncil"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "dashboard_items",
        sa.Column("template_fingerprint", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "dashboard_items",
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "dashboard_submissions",
        sa.Column("drift", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("dashboard_submissions", "drift")
    op.drop_column("dashboard_items", "confirmed_at")
    op.drop_column("dashboard_items", "template_fingerprint")
