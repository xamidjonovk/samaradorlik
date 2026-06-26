"""virtual_office — vo_sessions jadvali (ovozli kotib seanslari).

Ofis a'zoligi users/departments dan dinamik hisoblanadi (yangi jadval shart emas).
Topshiriqlar mavjud `tasks` jadvalida — vo_sessions faqat seans/transkript/
agentogram + yaratilgan task id'larni saqlaydi.

Revision ID: s1a000voffice01
Revises: r5a000region05
Create Date: 2026-06-26
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "s1a000voffice01"
down_revision = "r5a000region05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vo_sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("creator_id", UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("source_type", sa.String(length=16), nullable=False, server_default="chat"),
        sa.Column("source_key", sa.String(length=512), nullable=True),
        sa.Column("source_filename", sa.String(length=512), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="uploaded", index=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("messages", JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_task_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("NOW()")),
    )
    op.create_index("ix_vo_sessions_creator_created", "vo_sessions", ["creator_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_vo_sessions_creator_created", table_name="vo_sessions")
    op.drop_table("vo_sessions")
