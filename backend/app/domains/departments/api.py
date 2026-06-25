from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.domains.departments.models import Department
from app.domains.departments.schemas import (
    DepartmentCreate,
    DepartmentOut,
    DepartmentTree,
    DepartmentUpdate,
)
from app.domains.users.models import User
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

router = APIRouter(prefix="/departments", tags=["departments"])


@router.get("", response_model=list[DepartmentOut])
async def list_departments(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).order_by(Department.name))
    depts = result.scalars().all()
    out = []
    for d in depts:
        count = await db.scalar(select(func.count()).select_from(User).where(User.department_id == d.id, User.is_active == True))
        out.append(DepartmentOut.model_validate(d).model_copy(update={"member_count": count or 0}))
    return out


@router.get("/tree", response_model=list[DepartmentTree])
async def department_tree(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department))
    all_depts = result.scalars().all()

    # Build tree in memory.
    # NOTE: construct DepartmentTree from scalar fields, not from_attributes —
    # reading d.children on an async ORM instance triggers lazy-load outside
    # greenlet context.
    index: dict[UUID, DepartmentTree] = {}
    for d in all_depts:
        count = await db.scalar(select(func.count()).select_from(User).where(User.department_id == d.id, User.is_active == True))
        index[d.id] = DepartmentTree(
            id=d.id,
            name=d.name,
            code=d.code,
            parent_id=d.parent_id,
            head_id=d.head_id,
            created_at=d.created_at,
            member_count=count or 0,
            children=[],
        )

    roots: list[DepartmentTree] = []
    for node in index.values():
        if node.parent_id and node.parent_id in index:
            index[node.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


@router.get("/{dept_id}", response_model=DepartmentOut)
async def get_department(
    dept_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404)
    count = await db.scalar(select(func.count()).select_from(User).where(User.department_id == dept_id, User.is_active == True))
    return DepartmentOut.model_validate(dept).model_copy(update={"member_count": count or 0})


@router.post("", response_model=DepartmentOut, status_code=201)
async def create_department(
    body: DepartmentCreate,
    current_user: User = Depends(require_permission(Permission.ADMIN_DEPARTMENTS)),
    db: AsyncSession = Depends(get_db),
):
    dept = Department(**body.model_dump(exclude_none=True))
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.patch("/{dept_id}", response_model=DepartmentOut)
async def update_department(
    dept_id: UUID,
    body: DepartmentUpdate,
    current_user: User = Depends(require_permission(Permission.ADMIN_DEPARTMENTS)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404)

    data = body.model_dump(exclude_none=True)

    if "parent_id" in data and data["parent_id"] is not None:
        new_parent = data["parent_id"]
        if new_parent == dept_id:
            raise HTTPException(status_code=400, detail="Department cannot be its own parent")
        # Walk ancestry of new_parent — fail if dept_id appears (would form cycle).
        all_rows = await db.execute(select(Department.id, Department.parent_id))
        parent_map = {row.id: row.parent_id for row in all_rows.all()}
        cur = new_parent
        seen: set[UUID] = set()
        while cur is not None:
            if cur == dept_id:
                raise HTTPException(status_code=400, detail="Circular nesting detected")
            if cur in seen:
                break
            seen.add(cur)
            cur = parent_map.get(cur)

    for field, value in data.items():
        setattr(dept, field, value)
    await db.commit()
    await db.refresh(dept)
    return DepartmentOut.model_validate(dept)


@router.delete("/{dept_id}", status_code=204)
async def delete_department(
    dept_id: UUID,
    current_user: User = Depends(require_permission(Permission.ADMIN_DEPARTMENTS)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404)
    count = await db.scalar(select(func.count()).select_from(User).where(User.department_id == dept_id, User.is_active == True))
    if count:
        raise HTTPException(status_code=409, detail=f"Department has {count} active members. Reassign first.")
    child_count = await db.scalar(select(func.count()).select_from(Department).where(Department.parent_id == dept_id))
    if child_count:
        raise HTTPException(status_code=409, detail=f"Department has {child_count} sub-departments. Reassign or delete them first.")
    await db.delete(dept)
    await db.commit()
