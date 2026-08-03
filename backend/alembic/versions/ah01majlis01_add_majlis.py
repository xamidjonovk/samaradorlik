"""majlis: scheduled meetings, participants, attachments + permission keys

Adds three new tables and three permission keys. Nothing existing is altered:
no column is added to another table, no migration is edited, no endpoint moves.

`majlis:create` is granted to EVERY role on purpose. Today anyone may create a
meeting and this migration must not change that; the seam that lets an admin
narrow it later lives in `majlis/service.assert_can_include`, not here.

`majlis:manage` and `majlis:view_all` are elevated — they let someone touch or
see a meeting they are not part of. Super admin bypasses the table entirely
(permissions/service.has_permission), the rows are seeded for consistency with
how the other modules were seeded.

Revision ID: ah01majlis01
Revises: ag01merge_after_pull
Create Date: 2026-08-03
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "ah01majlis01"
down_revision = "ag01merge_after_pull"
branch_labels = None
depends_on = None


PERMISSION_SEEDS = [
    # key, category, label_uz, label_ru, label_en, description
    (
        "majlis:create",
        "majlis",
        "Majlis yaratish",
        "Создание совещания",
        "Create meeting",
        "Majlis belgilash, o'zi yaratgan majlisni tahrirlash va bekor qilish",
    ),
    (
        "majlis:manage",
        "majlis",
        "Barcha majlislarni boshqarish",
        "Управление всеми совещаниями",
        "Manage all meetings",
        "Boshqa xodim yaratgan majlisni tahrirlash yoki o'chirish",
    ),
    (
        "majlis:view_all",
        "majlis",
        "Barcha majlislarni ko'rish",
        "Просмотр всех совещаний",
        "View all meetings",
        "O'zi ishtirok etmaydigan majlislarni ham ko'rish",
    ),
]

#: Open by default — today's behaviour is "anyone can create".
ALL_ROLES = [
    "super_admin",
    "rahbar",
    "bolim_boshlighi",
    "reviewer",
    "xodim",
    "kuzatuvchi",
]
ELEVATED_ROLES = ["super_admin", "rahbar"]

ROLE_GRANTS = (
    [(role, "majlis:create") for role in ALL_ROLES]
    + [(role, "majlis:manage") for role in ELEVATED_ROLES]
    + [(role, "majlis:view_all") for role in ELEVATED_ROLES]
)


def upgrade() -> None:
    majlis_status = postgresql.ENUM(
        "scheduled", "cancelled", name="majlisstatus", create_type=False
    )
    majlis_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "majlis",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "duration_minutes", sa.Integer(), nullable=False, server_default="60"
        ),
        sa.Column(
            "creator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status", majlis_status, nullable=False, server_default="scheduled"
        ),
        sa.Column(
            "skip_reminder", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("reminder_armed_for", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_majlis_starts_at", "majlis", ["starts_at"])
    op.create_index("ix_majlis_creator_id", "majlis", ["creator_id"])
    op.create_index("ix_majlis_deleted_at", "majlis", ["deleted_at"])
    # The beat sweep and the month query both filter on this pair.
    op.create_index("ix_majlis_starts_at_status", "majlis", ["starts_at", "status"])

    op.create_table(
        "majlis_participant",
        sa.Column(
            "majlis_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("majlis.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("notice_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notice_status", sa.String(32), nullable=True),
        sa.Column("notice_error", sa.Text(), nullable=True),
        sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reminder_status", sa.String(32), nullable=True),
    )
    op.create_index(
        "ix_majlis_participant_user_id", "majlis_participant", ["user_id"]
    )

    op.create_table(
        "majlis_file",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "majlis_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("majlis.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(255), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_majlis_file_majlis_id", "majlis_file", ["majlis_id"])

    bind = op.get_bind()
    for key, category, uz, ru, en, description in PERMISSION_SEEDS:
        bind.execute(
            sa.text(
                """
                INSERT INTO permissions
                    (key, category, label_uz, label_ru, label_en, description, is_system)
                VALUES (:key, :category, :uz, :ru, :en, :description, false)
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {
                "key": key,
                "category": category,
                "uz": uz,
                "ru": ru,
                "en": en,
                "description": description,
            },
        )

    for role, perm_key in ROLE_GRANTS:
        bind.execute(
            sa.text(
                """
                INSERT INTO role_permissions (role, permission_key)
                VALUES (:role, :permission_key)
                ON CONFLICT (role, permission_key) DO NOTHING
                """
            ),
            {"role": role, "permission_key": perm_key},
        )


def downgrade() -> None:
    keys = tuple(seed[0] for seed in PERMISSION_SEEDS)
    bind = op.get_bind()
    bind.execute(
        sa.text("DELETE FROM role_permissions WHERE permission_key IN :keys").bindparams(
            sa.bindparam("keys", value=keys, expanding=True)
        )
    )
    bind.execute(
        sa.text(
            "DELETE FROM user_permission_overrides WHERE permission_key IN :keys"
        ).bindparams(sa.bindparam("keys", value=keys, expanding=True))
    )
    bind.execute(
        sa.text("DELETE FROM permissions WHERE key IN :keys").bindparams(
            sa.bindparam("keys", value=keys, expanding=True)
        )
    )

    op.drop_index("ix_majlis_file_majlis_id", table_name="majlis_file")
    op.drop_table("majlis_file")
    op.drop_index("ix_majlis_participant_user_id", table_name="majlis_participant")
    op.drop_table("majlis_participant")
    op.drop_index("ix_majlis_starts_at_status", table_name="majlis")
    op.drop_index("ix_majlis_deleted_at", table_name="majlis")
    op.drop_index("ix_majlis_creator_id", table_name="majlis")
    op.drop_index("ix_majlis_starts_at", table_name="majlis")
    op.drop_table("majlis")
    postgresql.ENUM(name="majlisstatus").drop(op.get_bind(), checkfirst=True)
