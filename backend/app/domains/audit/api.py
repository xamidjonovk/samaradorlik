"""TZ §4 — audit log PDF/Excel export + browse list.

GET /audit/export?task_id=&format=pdf|xlsx — async job, returns 202 + job_id.
GET /audit — synchronous paged list for the admin viewer UI.

Both accept the same filters: entity_type / entity_id / user_id / action /
task_id / from / to.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.domains.auth.deps import get_current_user
from app.celery.tasks.audit_export import export_audit_log
from app.domains.audit.models import AuditLog
from app.shared.core.rbac import Permission, has_permission
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


def _require_audit(user: User) -> None:
    if not has_permission(user.role, Permission.ADMIN_AUDIT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")


class AuditLogOut(BaseModel):
    id: UUID
    entity_type: str
    entity_id: str
    action: str
    old_data: dict | None = None
    new_data: dict | None = None
    user_id: UUID | None = None
    user_email: str | None = None
    user_full_name: str | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditLogListOut(BaseModel):
    items: list[AuditLogOut]
    total: int
    page: int
    page_size: int


@router.get("/export", status_code=status.HTTP_202_ACCEPTED)
async def export_audit(
    format: Literal["pdf", "xlsx"] = Query("xlsx"),
    task_id: Optional[UUID] = Query(None),
    entity_type: Optional[str] = Query(None, max_length=50),
    entity_id: Optional[str] = Query(None, max_length=50),
    user_id: Optional[UUID] = Query(None),
    action: Optional[str] = Query(None, max_length=50),
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),  # noqa: ARG001 — kept for future row-level checks
    current_user: User = Depends(get_current_user),
):
    _require_audit(current_user)
    if from_ and to and to <= from_:
        raise HTTPException(status_code=400, detail="`to` must be after `from`")

    job_id = str(uuid.uuid4())
    export_audit_log.delay(
        job_id=job_id,
        requester_id=str(current_user.id),
        fmt=format,
        entity_type=entity_type,
        entity_id=entity_id,
        task_id=str(task_id) if task_id else None,
        user_id=str(user_id) if user_id else None,
        action=action,
        from_dt=from_.isoformat() if from_ else None,
        to_dt=to.isoformat() if to else None,
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "format": format,
        "message": "Export queued. Download link will be delivered via notification when ready.",
    }


@router.get("", response_model=AuditLogListOut)
async def list_audit(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    entity_type: Optional[str] = Query(None, max_length=50),
    entity_id: Optional[str] = Query(None, max_length=50),
    action: Optional[str] = Query(None, max_length=50),
    user_id: Optional[UUID] = Query(None),
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_audit(current_user)
    if from_ and to and to <= from_:
        raise HTTPException(status_code=400, detail="`to` must be after `from`")

    U = aliased(User)
    base = select(AuditLog, U).join(U, AuditLog.user_id == U.id, isouter=True)
    filters = []
    if entity_type:
        filters.append(AuditLog.entity_type == entity_type)
    if entity_id:
        filters.append(AuditLog.entity_id == entity_id)
    if action:
        filters.append(AuditLog.action == action)
    if user_id:
        filters.append(AuditLog.user_id == user_id)
    if from_:
        filters.append(AuditLog.created_at >= from_)
    if to:
        filters.append(AuditLog.created_at < to)
    for f in filters:
        base = base.where(f)

    count_q = select(func.count(AuditLog.id))
    for f in filters:
        count_q = count_q.where(f)
    total = await db.scalar(count_q) or 0

    q = (
        base.order_by(AuditLog.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(q)).all()

    items = [
        AuditLogOut(
            id=row.id,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            action=row.action,
            old_data=row.old_data,
            new_data=row.new_data,
            user_id=row.user_id,
            user_email=row.user_email or (u.email if u else None),
            user_full_name=u.full_name if u else None,
            ip_address=row.ip_address,
            created_at=row.created_at,
        )
        for (row, u) in rows
    ]

    return AuditLogListOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )
