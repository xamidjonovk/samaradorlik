"""Align module visibility with seniority and employee access rules."""

from alembic import op
import sqlalchemy as sa

revision = "aw05visibility"
down_revision = "aw04actionwhy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Every signed-in staff account can open the problem workspace.  The API
    # still scopes records to the reporter/leader/participant rules.
    op.execute(sa.text("""
        INSERT INTO role_permissions (role, permission_key, granted_at)
        VALUES ('kuzatuvchi', 'problem:view_own', now())
        ON CONFLICT (role, permission_key) DO NOTHING
    """))

    # Level 1–3 employees may use the AI workspace.  The server additionally
    # checks users.level <= 3, so a lower-level account cannot gain access by
    # inheriting the xodim role alone.
    keys = (
        "ai_command:view",
        "ai_command:create_case",
        "ai_command:run_council",
        "ai_command:view_evidence",
        "ai_command:simulate",
        "ai_command:propose_action",
    )
    for key in keys:
        op.execute(sa.text("""
            INSERT INTO role_permissions (role, permission_key, granted_at)
            VALUES (:role, :key, now())
            ON CONFLICT (role, permission_key) DO NOTHING
        """).bindparams(role="xodim", key=key))
        op.execute(sa.text("""
            INSERT INTO role_permissions (role, permission_key, granted_at)
            VALUES (:role, :key, now())
            ON CONFLICT (role, permission_key) DO NOTHING
        """).bindparams(role="reviewer", key=key))


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM role_permissions WHERE role = 'kuzatuvchi' AND permission_key = 'problem:view_own'"))
    op.execute(sa.text("DELETE FROM role_permissions WHERE role IN ('xodim', 'reviewer') AND permission_key LIKE 'ai_command:%'"))
