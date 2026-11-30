"""users.job_title — display-only lavozim nomi

Admin-set job position name (e.g. "Bosh mutaxassis"). Unlike role_description
it is never fed to the LLM / assignee-matching queries, so it carries no
prompt-injection surface — display only.

  - users.job_title  varchar(255), null

Chained off zz01merge_roledesc_form — the single head at time of writing.

Revision ID: ab01jobtitle01
Revises: zz01merge_roledesc_form
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "ab01jobtitle01"
down_revision: Union[str, None] = "zz01merge_roledesc_form"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("job_title", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "job_title")
