"""TZ §4 — audit log PDF/Excel export.

GET /audit/export?task_id=&format=pdf|xlsx

Also accepts entity_type / entity_id / user_id / action / from / to for broader
queries. Enqueues a Celery job and returns 202 + job_id. Completion notification
carries a presigned MinIO URL (24h TTL).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.celery.tasks.audit_export import export_audit_log
from app.shared.core.rbac import Permission, has_permission
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


def _require_audit(user: User) -> None:
    if not has_permission(user.role, Permission.ADMIN_AUDIT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")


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
