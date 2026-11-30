"""merge majlis and dashboard_files heads

Revision ID: al01mergemajlisdash01
Revises: ai01majlis02, ak01dashfileslabel01
Create Date: 2026-08-03 15:19:48.776797

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'al01mergemajlisdash01'
down_revision: Union[str, None] = ('ai01majlis02', 'ak01dashfileslabel01')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
