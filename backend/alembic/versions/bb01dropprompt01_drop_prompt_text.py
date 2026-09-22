"""LLM dashboard pipeline olib tashlandi: prompt_text ustuni o'chiriladi

Dashboard endi promt bilan emas, KATAK TANLASH bilan quriladi
(`dashboard_files/spec.py`). `prompt_text` faqat LLM'ga beriladigan
ko'rsatma edi va uni yozadigan ham, o'qiydigan ham qolmadi.

QAYTARISH: `downgrade` ustunni qayta qo'shadi, lekin MATNLARNI tiklamaydi —
ular bu migratsiyada butunlay o'chadi. Shuning uchun downgrade bo'sh satr
default bilan qo'shadi.

Revision ID: bb01dropprompt01
Revises: ba01manualdash01
"""
from alembic import op
import sqlalchemy as sa

revision = "bb01dropprompt01"
down_revision = "ba01manualdash01"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("dashboard_items", "prompt_text")


def downgrade() -> None:
    # NOT NULL ustunni bo'sh jadvalga ham qo'sha olish uchun server_default
    # kerak; eski matnlar qaytmaydi.
    op.add_column(
        "dashboard_items",
        sa.Column("prompt_text", sa.Text(), nullable=False, server_default=""),
    )
