"""seed/fix Hokim task-flow rule for RAHBAR (dept-heads only)

The 'Hokim' rule was authored via the admin UI with scope_role=BOLIM_BOSHLIGHI
and allow_cross_dept=false, so a RAHBAR (Hokim, level 1) matched no rule and got
an empty assignable list. Goal: Rahbar assigns ONLY to department heads
(level 2) across all departments.

Idempotent:
  - if a rule named 'Hokim' exists → correct its scope_role/level/cross_dept.
  - else → insert one, scoped to the root department (parent_id IS NULL) if any.

Revision ID: x3a000review03
Revises: x2a000review02
"""
from typing import Sequence, Union

from alembic import op

revision: str = "x3a000review03"
down_revision: Union[str, None] = "x2a000review02"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Correct an existing Hokim rule in place (preserves its id + dept scope).
    op.execute(
        """
        UPDATE task_flow_rules
        SET scope_role = 'RAHBAR',
            min_level = 2,
            max_level = 2,
            allow_cross_dept = true,
            allow_assign_creator = false,
            enabled = true,
            updated_at = now()
        WHERE name = 'Hokim'
        """
    )
    # If none existed, seed one. scope_department_id is left NULL (wildcard) so
    # the rule is portable across environments; cross_dept=true means the dept
    # scope is irrelevant to the resulting assignable set anyway.
    op.execute(
        """
        INSERT INTO task_flow_rules
            (id, name, scope_role, scope_department_id,
             min_level, max_level, allow_cross_dept, allow_assign_creator,
             enabled, priority, created_at, updated_at)
        SELECT gen_random_uuid(), 'Hokim', 'RAHBAR', NULL,
               2, 2, true, false,
               true, 1, now(), now()
        WHERE NOT EXISTS (SELECT 1 FROM task_flow_rules WHERE name = 'Hokim')
        """
    )


def downgrade() -> None:
    # Revert the scope_role change only; leave any seeded row (harmless).
    op.execute(
        """
        UPDATE task_flow_rules
        SET scope_role = 'BOLIM_BOSHLIGHI',
            allow_cross_dept = false,
            updated_at = now()
        WHERE name = 'Hokim'
        """
    )
