"""add nav:* permission keys and department permission overrides

Revision ID: bc01navperms01
Revises: bb01dropprompt01
Create Date: 2026-09-22

Adds the department layer that sits between role and per-user overrides, and
seeds one ``nav:<module>`` catalog key per top-level sidebar module.

The seed grants every nav key to super_admin and admin so the admin UI stays
reachable. Other roles get nothing here on purpose: the resolver falls back to
DEFAULT_NAV_KEYS when a user ends up with no nav key at all, so existing users
keep a working sidebar until an admin configures them.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from app.domains.permissions.nav import NAV_CATEGORY, NAV_MODULES, nav_key

revision = "bc01navperms01"
down_revision = "bb01dropprompt01"
branch_labels = None
depends_on = None

# Roles that get the full nav set seeded, so nobody loses the admin screens.
_FULL_NAV_ROLES = ("super_admin", "admin")


def upgrade() -> None:
    op.create_table(
        "department_permission_overrides",
        sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_key", sa.String(length=64), nullable=False),
        sa.Column("allow", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["department_id"], ["departments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["permission_key"], ["permissions.key"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["granted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("department_id", "permission_key"),
    )
    op.create_index(
        "ix_department_permission_overrides_dept",
        "department_permission_overrides",
        ["department_id"],
    )

    # Seed the nav:* catalog keys.
    conn = op.get_bind()
    for module, _href, label_uz, label_ru, label_en in NAV_MODULES:
        conn.execute(
            sa.text(
                """
                INSERT INTO permissions
                    (key, category, label_uz, label_ru, label_en, description, is_system)
                VALUES (:key, :category, :uz, :ru, :en, :description, true)
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {
                "key": nav_key(module),
                "category": NAV_CATEGORY,
                "uz": label_uz,
                "ru": label_ru,
                "en": label_en,
                "description": f"Yon menyuda '{label_uz}' bo'limini ko'rish",
            },
        )

    # Grant the full nav set to the admin roles.
    for role in _FULL_NAV_ROLES:
        for module, *_ in NAV_MODULES:
            conn.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (role, permission_key)
                    VALUES (:role, :key)
                    ON CONFLICT (role, permission_key) DO NOTHING
                    """
                ),
                {"role": role, "key": nav_key(module)},
            )


def downgrade() -> None:
    conn = op.get_bind()
    keys = [nav_key(module) for module, *_ in NAV_MODULES]

    # role_permissions and user overrides cascade from the catalog delete.
    conn.execute(
        sa.text("DELETE FROM permissions WHERE key = ANY(:keys)"),
        {"keys": keys},
    )

    op.drop_index(
        "ix_department_permission_overrides_dept",
        table_name="department_permission_overrides",
    )
    op.drop_table("department_permission_overrides")
