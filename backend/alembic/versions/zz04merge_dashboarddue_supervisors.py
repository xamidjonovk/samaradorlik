"""merge dashboard due and task supervisors heads

Revision ID: zz04merge_dash_sup
Revises: au02dashboarddue, zz03task_supervisors
Create Date: 2026-08-13
"""
from typing import Sequence, Union


revision: str = "zz04merge_dash_sup"
down_revision: Union[str, tuple, None] = ("au02dashboarddue", "zz03task_supervisors")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
