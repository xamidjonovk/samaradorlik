"""Org tree bounded context — tashkiliy daraxt.

Bitta endpoint: bo'lim ierarxiyasi → xodimlar → har bir xodimning joriy ish
hajmi (IN_PROGRESS topshiriqlar soni) + samaradorlik bali. Ko'rish ruxsati
`org_tree:view` (default — faqat admin). Ko'rish doirasi rolga bog'liq:

* RAHBAR / SUPER_ADMIN  → butun tashkilot (barcha ildiz bo'limlar).
* boshqa rollar (masalan BOLIM_BOSHLIGHI) → faqat o'z bo'limi va uning ichki
  bo'limlari (subtree). Bo'limsiz foydalanuvchi → bo'sh.
"""
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import require_permission
from app.domains.departments.models import Department
from app.domains.org_tree.schemas import OrgDeptNode, OrgEmployee, OrgTreeResponse
from app.domains.tasks.models import TaskAssignee, TaskStatus
from app.domains.users.models import User
from app.shared.core.rbac import Permission, Role
from app.shared.db.session import get_db

router = APIRouter(prefix="/org-tree", tags=["org-tree"])

_FULL_SCOPE_ROLES = {Role.RAHBAR, Role.SUPER_ADMIN}


@router.get("", response_model=OrgTreeResponse)
async def org_tree(
    current_user: User = Depends(require_permission(Permission.ORG_TREE_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    # --- 1. Departments ---------------------------------------------------
    dept_rows = (await db.execute(select(Department))).scalars().all()

    # --- 2. Active members per department --------------------------------
    user_rows = (
        await db.execute(
            select(User).where(User.is_active == True, User.deleted_at.is_(None))
        )
    ).scalars().all()

    # --- 3. In-progress task counts per user (single grouped query) ------
    count_rows = await db.execute(
        select(TaskAssignee.user_id, func.count())
        .where(TaskAssignee.status == TaskStatus.IN_PROGRESS)
        .group_by(TaskAssignee.user_id)
    )
    in_progress: dict[UUID, int] = {uid: cnt for uid, cnt in count_rows.all()}

    members_by_dept: dict[UUID, list[OrgEmployee]] = {}
    for u in user_rows:
        if u.department_id is None:
            continue
        dept = next((d for d in dept_rows if d.id == u.department_id), None)
        members_by_dept.setdefault(u.department_id, []).append(
            OrgEmployee(
                id=u.id,
                full_name=u.full_name,
                role=u.role.value if hasattr(u.role, "value") else str(u.role),
                level=u.level,
                score=u.score,
                is_head=bool(dept and dept.head_id == u.id),
                in_progress_count=in_progress.get(u.id, 0),
            )
        )
    # Head first, then by seniority level (1 = highest), then name.
    for members in members_by_dept.values():
        members.sort(key=lambda m: (not m.is_head, m.level, m.full_name))

    # --- 4. Build dept nodes + parent index ------------------------------
    index: dict[UUID, OrgDeptNode] = {}
    for d in dept_rows:
        members = members_by_dept.get(d.id, [])
        index[d.id] = OrgDeptNode(
            id=d.id,
            name=d.name,
            code=d.code,
            parent_id=d.parent_id,
            head_id=d.head_id,
            member_count=len(members),
            members=members,
            children=[],
        )
    for node in index.values():
        if node.parent_id and node.parent_id in index:
            index[node.parent_id].children.append(node)
    for node in index.values():
        node.children.sort(key=lambda c: c.name)

    # --- 5. Scope by role -------------------------------------------------
    if current_user.role in _FULL_SCOPE_ROLES:
        roots = [n for n in index.values() if not (n.parent_id and n.parent_id in index)]
        roots.sort(key=lambda c: c.name)
        return OrgTreeResponse(scope="all", roots=roots)

    # Restricted: own department subtree only.
    own = index.get(current_user.department_id) if current_user.department_id else None
    return OrgTreeResponse(scope="department", roots=[own] if own else [])
