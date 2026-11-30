"""Task-flow assignment policy.

Given an *assigner* (task creator), resolve the set of users they may place on a
task's assignee list. The active rule is the most specific enabled TaskFlowRule
matching the assigner's (role, department); if none match, a safe built-in
default applies. The creator is always excluded unless a rule opts in.

This module is the single source of truth for assignment legality. The
TaskCreate endpoint calls ``validate_assignment`` (the security boundary); the
web/mobile dropdowns call ``get_assignable_users`` for UX parity.
"""
import uuid
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.departments.models import Department
from app.domains.taskflow.models import TaskFlowRule
from app.domains.users.models import User
from app.shared.core.rbac import Role


@dataclass(frozen=True)
class _Policy:
    min_level: int
    max_level: int
    allow_cross_dept: bool
    allow_assign_creator: bool


async def _department_subtree_ids(db: AsyncSession, root_id: uuid.UUID) -> set[uuid.UUID]:
    """Return root_id plus all descendant department ids (BFS over parent_id)."""
    ids: set[uuid.UUID] = {root_id}
    frontier = [root_id]
    while frontier:
        rows = (
            await db.execute(
                select(Department.id).where(Department.parent_id.in_(frontier))
            )
        ).scalars().all()
        fresh = [d for d in rows if d not in ids]
        ids.update(fresh)
        frontier = fresh
    return ids


async def _resolve_policy(db: AsyncSession, assigner: User) -> _Policy | None:
    """Most specific enabled rule for this assigner, or None if none match.

    Default-deny: when no rule covers the assigner's (role, department), there is
    no policy and the assigner may assign nobody (super_admin is handled
    separately as a hard override).
    """
    # NOTE: use IS NULL / = explicitly. ``col.in_([None, x])`` compiles to
    # ``col IN (NULL, x)`` and SQL never matches NULL via ``=``, so wildcard
    # (NULL-scope) rules would silently never apply.
    rules = (
        await db.execute(
            select(TaskFlowRule).where(
                TaskFlowRule.enabled.is_(True),
                or_(
                    TaskFlowRule.scope_role.is_(None),
                    TaskFlowRule.scope_role == assigner.role,
                ),
                or_(
                    TaskFlowRule.scope_department_id.is_(None),
                    TaskFlowRule.scope_department_id == assigner.department_id,
                ),
            )
        )
    ).scalars().all()

    if rules:
        # Specificity: role-match + dept-match each add a point; ties broken by
        # the lower priority value, then a stable id sort for determinism.
        def specificity(r: TaskFlowRule) -> tuple:
            score = (r.scope_role is not None) + (r.scope_department_id is not None)
            return (-score, r.priority, str(r.id))

        r = sorted(rules, key=specificity)[0]
        return _Policy(r.min_level, r.max_level, r.allow_cross_dept, r.allow_assign_creator)

    # Default-deny: no configured flow for this assigner.
    return None


def _active_users_query():
    return select(User).where(
        User.is_active.is_(True),
        User.deleted_at.is_(None),
        User.assignment_locked.is_(False),
    )


async def get_assignable_users(db: AsyncSession, assigner: User) -> list[User]:
    """Active users the assigner may put on an assignee list.

    - super_admin: hard override — the full active directory (minus self).
    - any other role: governed by the matching TaskFlowRule. No rule → empty.
    """
    if assigner.role == Role.SUPER_ADMIN:
        q = _active_users_query().where(User.id != assigner.id)
        return list(
            (await db.execute(q.order_by(User.level.asc(), User.full_name.asc())))
            .scalars()
            .all()
        )

    policy = await _resolve_policy(db, assigner)
    if policy is None:
        # No task-flow rule covers this role → nobody is assignable.
        return []

    q = _active_users_query().where(
        User.level >= policy.min_level,
        User.level <= policy.max_level,
    )

    if not policy.allow_cross_dept:
        if assigner.department_id is None:
            # No department → can only target self's (empty) scope. Nobody.
            return []
        dept_ids = await _department_subtree_ids(db, assigner.department_id)
        q = q.where(User.department_id.in_(dept_ids))

    users = list((await db.execute(q.order_by(User.level.asc(), User.full_name.asc()))).scalars().all())

    if not policy.allow_assign_creator:
        users = [u for u in users if u.id != assigner.id]

    return users


async def validate_assignment(
    db: AsyncSession, assigner: User, assignee_ids: list[uuid.UUID]
) -> None:
    """Raise ValueError if any assignee is outside the assigner's allowed set.

    super_admin is a hard override (may assign anyone but themselves). Every
    other role is default-deny: with no matching TaskFlowRule, the allowed set is
    empty and any assignee is rejected.
    """
    if not assignee_ids:
        return

    if assigner.role == Role.SUPER_ADMIN:
        if assigner.id in set(assignee_ids):
            raise ValueError("Vazifa yaratuvchini ijrochi sifatida tanlab bo‘lmaydi")
        return

    if await _resolve_policy(db, assigner) is None:
        raise ValueError(
            "Sizning rolingiz uchun topshiriq oqimi sozlanmagan — "
            "ijrochi tayinlay olmaysiz (admin bilan bog‘laning)"
        )

    allowed = {u.id for u in await get_assignable_users(db, assigner)}
    illegal = [i for i in assignee_ids if i not in allowed]
    if illegal:
        raise ValueError(
            "Ushbu ijrochilarni tayinlash mumkin emas (oqim sozlamalari): "
            + ", ".join(str(i) for i in illegal)
        )


async def split_assignees(
    db: AsyncSession, assigner: User, assignee_ids: list[uuid.UUID]
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Split requested assignees into (allowed, rejected) per the flow policy.

    Non-raising counterpart to ``validate_assignment``. Creation paths that must
    not hard-fail (V-office, AI worker, recurring, reassign) use this to keep the
    legal assignees and hand the rest to ``flag_task_for_review``. Order-preserving
    and de-duplicated. super_admin gets everyone but self; a role with no matching
    rule gets an empty allowed set (everything rejected).
    """
    if not assignee_ids:
        return [], []

    # preserve request order, drop dups
    seen: set[uuid.UUID] = set()
    ordered = [i for i in assignee_ids if not (i in seen or seen.add(i))]

    if assigner.role == Role.SUPER_ADMIN:
        allowed_ids = {i for i in ordered if i != assigner.id}
    else:
        allowed_ids = {u.id for u in await get_assignable_users(db, assigner)}

    allowed = [i for i in ordered if i in allowed_ids]
    rejected = [i for i in ordered if i not in allowed_ids]
    return allowed, rejected


async def find_reviewers(db: AsyncSession, creator: User) -> list[User]:
    """REVIEWER-role users who oversee this creator's scope.

    A reviewer reviews tasks raised within their department subtree (§ review
    flow: reviewers sit at the level of the allowed task creators and review what
    their department heads create). Reviewers are scoped to the creator's
    department subtree; when the creator has no department, fall back to any
    active reviewer so a flagged task is never orphaned.
    """
    q = _active_users_query().where(User.role == Role.REVIEWER)
    if creator.department_id is not None:
        dept_ids = await _department_subtree_ids(db, creator.department_id)
        q = q.where(User.department_id.in_(dept_ids))
    reviewers = list((await db.execute(q)).scalars().all())
    return [u for u in reviewers if u.id != creator.id]


async def flag_task_for_review(
    db: AsyncSession,
    task,
    *,
    creator: User,
    rejected_ids: list[uuid.UUID],
    context: str = "",
) -> None:
    """Mark a task as needing review and notify creator + scoped reviewers.

    Called by any creation path that assigned only the allowed subset because
    ``rejected_ids`` fell outside the flow policy. Sets task.needs_review +
    task.review_reason (persisted by the caller's commit) and publishes a
    notification to the creator and every REVIEWER in the creator's subtree so
    they can reassign to an allowed user or coordinate with an admin.
    """
    # local imports avoid a module-load cycle (notifications → tasks → taskflow).
    from app.shared.notifications import publisher as notifier
    from app.shared.notifications.events import NotificationEvent

    if not rejected_ids:
        return

    ids_str = ", ".join(str(i) for i in rejected_ids)
    reason = (
        f"Oqim sozlamalariga zid ijrochilar tayinlanmadi: {ids_str}."
        " Ruxsat etilgan ijrochilar bilan yaratildi — ko‘rib chiqing va qayta tayinlang."
    )
    if context:
        reason = f"[{context}] {reason}"

    task.needs_review = True
    task.review_reason = reason

    title = f"Ko‘rib chiqish kerak: {task.title}"
    data = {
        "task_id": str(task.id),
        "rejected_assignee_ids": [str(i) for i in rejected_ids],
        "context": context,
    }

    targets: dict[uuid.UUID, User | None] = {creator.id: creator}
    for r in await find_reviewers(db, creator):
        targets.setdefault(r.id, r)

    for uid in targets:
        await notifier.publish(
            db,
            NotificationEvent(
                user_id=uid,
                notif_type="task_needs_review",
                event_type="task.needs_review",
                title=title,
                body=reason[:240],
                data=data,
                sender_id=creator.id,
            ),
        )
