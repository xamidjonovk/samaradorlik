"""Task-flow API.

- Admin (SUPER_ADMIN, via TASKFLOW_CONFIG) CRUD over assignment rules.
- Any authenticated assigner: the policy-filtered assignable-user list that the
  web/mobile task-create dropdowns consume.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.domains.taskflow import service as flow_service
from app.domains.taskflow.models import TaskFlowRule
from app.domains.taskflow.schemas import (
    TaskFlowRuleCreate,
    TaskFlowRuleOut,
    TaskFlowRuleUpdate,
)
from app.domains.users.models import User
from app.domains.users.schemas import UserOut
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

router = APIRouter(prefix="/task-flow", tags=["task-flow"])


# --------------------------------------------------------------------------- #
# Assignable users — consumed by task-create UI (web + mobile). Any assigner.
# --------------------------------------------------------------------------- #
@router.get("/assignable-users", response_model=list[UserOut])
async def assignable_users(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Users the current user may put on a new task's assignee list.

    Applies the active task-flow policy: department-head scoping, level band,
    and creator exclusion. This is a UX convenience; the create endpoint
    re-validates server-side.
    """
    users = await flow_service.get_assignable_users(db, current_user)
    return [UserOut.model_validate(u) for u in users]


# --------------------------------------------------------------------------- #
# Admin rule management — SUPER_ADMIN only (TASKFLOW_CONFIG).
# --------------------------------------------------------------------------- #
@router.get("/rules", response_model=list[TaskFlowRuleOut])
async def list_rules(
    _: User = Depends(require_permission(Permission.TASKFLOW_CONFIG)),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(TaskFlowRule).order_by(
                TaskFlowRule.priority.asc(), TaskFlowRule.created_at.asc()
            )
        )
    ).scalars().all()
    return [TaskFlowRuleOut.model_validate(r) for r in rows]


@router.post("/rules", response_model=TaskFlowRuleOut, status_code=status.HTTP_201_CREATED)
async def create_rule(
    body: TaskFlowRuleCreate,
    _: User = Depends(require_permission(Permission.TASKFLOW_CONFIG)),
    db: AsyncSession = Depends(get_db),
):
    rule = TaskFlowRule(**body.model_dump())
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return TaskFlowRuleOut.model_validate(rule)


@router.put("/rules/{rule_id}", response_model=TaskFlowRuleOut)
async def update_rule(
    rule_id: UUID,
    body: TaskFlowRuleUpdate,
    _: User = Depends(require_permission(Permission.TASKFLOW_CONFIG)),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(select(TaskFlowRule).where(TaskFlowRule.id == rule_id))
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")

    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(rule, k, v)
    if rule.min_level > rule.max_level:
        raise HTTPException(status_code=422, detail="min_level must be ≤ max_level")

    await db.commit()
    await db.refresh(rule)
    return TaskFlowRuleOut.model_validate(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: UUID,
    _: User = Depends(require_permission(Permission.TASKFLOW_CONFIG)),
    db: AsyncSession = Depends(get_db),
):
    rule = (
        await db.execute(select(TaskFlowRule).where(TaskFlowRule.id == rule_id))
    ).scalar_one_or_none()
    if rule is None:
        raise HTTPException(status_code=404, detail="Rule not found")
    await db.delete(rule)
    await db.commit()
