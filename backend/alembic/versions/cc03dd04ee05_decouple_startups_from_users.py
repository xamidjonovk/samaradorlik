"""decouple startup module from users table — pure records

Drop all user FK columns from the startups domain:
  - startups.created_by
  - startup_files.uploaded_by
  - startup_members.user_id (replace with free-text name VARCHAR(255) NOT NULL)
  - startup_status_changes.changed_by

Revision ID: cc03dd04ee05
Revises: bb02cc03dd04
Create Date: 2026-05-12 14:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from alembic import op


revision: str = "cc03dd04ee05"
down_revision: Union[str, tuple, None] = "bb02cc03dd04"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- startups: drop created_by ---
    op.drop_constraint(
        "startups_created_by_fkey",
        "startups",
        type_="foreignkey",
    )
    op.drop_column("startups", "created_by")

    # --- startup_files: drop uploaded_by ---
    op.drop_constraint(
        "startup_files_uploaded_by_fkey",
        "startup_files",
        type_="foreignkey",
    )
    op.drop_column("startup_files", "uploaded_by")

    # --- startup_members: drop unique constraint, drop user_id, add name ---
    op.drop_constraint(
        "uq_startup_members_startup_user",
        "startup_members",
        type_="unique",
    )
    op.drop_constraint(
        "startup_members_user_id_fkey",
        "startup_members",
        type_="foreignkey",
    )
    op.drop_column("startup_members", "user_id")
    op.add_column(
        "startup_members",
        sa.Column("name", sa.String(255), nullable=False, server_default=""),
    )
    # Remove the server_default now that it's only needed for the ADD COLUMN
    op.alter_column("startup_members", "name", server_default=None)

    # --- startup_status_changes: drop changed_by ---
    op.drop_constraint(
        "startup_status_changes_changed_by_fkey",
        "startup_status_changes",
        type_="foreignkey",
    )
    op.drop_column("startup_status_changes", "changed_by")


def downgrade() -> None:
    # startup_status_changes: restore changed_by
    op.add_column(
        "startup_status_changes",
        sa.Column(
            "changed_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,  # nullable for safe restore (no data)
        ),
    )
    op.create_foreign_key(
        "startup_status_changes_changed_by_fkey",
        "startup_status_changes",
        "users",
        ["changed_by"],
        ["id"],
        ondelete="RESTRICT",
    )

    # startup_members: restore user_id + unique constraint, drop name
    op.drop_column("startup_members", "name")
    op.add_column(
        "startup_members",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            nullable=True,  # nullable for safe restore
        ),
    )
    op.create_foreign_key(
        "startup_members_user_id_fkey",
        "startup_members",
        "users",
        ["user_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_unique_constraint(
        "uq_startup_members_startup_user",
        "startup_members",
        ["startup_id", "user_id"],
    )

    # startup_files: restore uploaded_by
    op.add_column(
        "startup_files",
        sa.Column(
            "uploaded_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,  # nullable for safe restore
        ),
    )
    op.create_foreign_key(
        "startup_files_uploaded_by_fkey",
        "startup_files",
        "users",
        ["uploaded_by"],
        ["id"],
        ondelete="RESTRICT",
    )

    # startups: restore created_by
    op.add_column(
        "startups",
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            nullable=True,  # nullable for safe restore
        ),
    )
    op.create_foreign_key(
        "startups_created_by_fkey",
        "startups",
        "users",
        ["created_by"],
        ["id"],
        ondelete="RESTRICT",
    )
