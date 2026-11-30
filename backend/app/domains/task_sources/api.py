from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user, require_permission
from app.domains.task_sources import service as source_svc
from app.domains.task_sources.schemas import (
    TaskSourceCreate,
    TaskSourceOut,
    TaskSourceReorder,
    TaskSourceUpdate,
)
from app.domains.users.models import User
from app.shared.core.rbac import Permission
from app.shared.db.session import get_db

router = APIRouter(prefix="/task-sources", tags=["task-sources"])


@router.get("", response_model=list[TaskSourceOut])
async def list_task_sources(
    with_counts: bool = Query(
        False,
        description="Include per-source task counts (admin page only — it costs a GROUP BY over tasks).",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Readable by any authenticated user — the create-task dropdown needs it."""
    sources = await source_svc.list_sources(db)
    if not with_counts:
        return [TaskSourceOut.model_validate(s) for s in sources]

    counts = await source_svc.task_counts(db)
    return [
        TaskSourceOut.model_validate(s).model_copy(
            update={"task_count": counts.get(s.id, 0)}
        )
        for s in sources
    ]


@router.post("", response_model=TaskSourceOut, status_code=201)
async def create_task_source(
    body: TaskSourceCreate,
    current_user: User = Depends(require_permission(Permission.ADMIN_SETTINGS)),
    db: AsyncSession = Depends(get_db),
):
    try:
        source = await source_svc.create_source(db, body.name)
    except source_svc.SourceConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return TaskSourceOut.model_validate(source)


@router.put("/reorder", response_model=list[TaskSourceOut])
async def reorder_task_sources(
    body: TaskSourceReorder,
    current_user: User = Depends(require_permission(Permission.ADMIN_SETTINGS)),
    db: AsyncSession = Depends(get_db),
):
    """Persist the admin's drag-and-drop order — the dashboard reads it too."""
    try:
        sources = await source_svc.reorder_sources(db, body.ids)
    except source_svc.SourceConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    counts = await source_svc.task_counts(db)
    return [
        TaskSourceOut.model_validate(s).model_copy(
            update={"task_count": counts.get(s.id, 0)}
        )
        for s in sources
    ]


@router.patch("/{source_id}", response_model=TaskSourceOut)
async def update_task_source(
    source_id: UUID,
    body: TaskSourceUpdate,
    current_user: User = Depends(require_permission(Permission.ADMIN_SETTINGS)),
    db: AsyncSession = Depends(get_db),
):
    source = await source_svc.get_source(db, source_id)
    if not source:
        raise HTTPException(status_code=404)

    if body.name is not None:
        try:
            source = await source_svc.rename_source(db, source, body.name)
        except source_svc.SourceConflict as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    count = await source_svc.task_count(db, source_id)
    return TaskSourceOut.model_validate(source).model_copy(update={"task_count": count})


@router.delete("/{source_id}", status_code=204)
async def delete_task_source(
    source_id: UUID,
    current_user: User = Depends(require_permission(Permission.ADMIN_SETTINGS)),
    db: AsyncSession = Depends(get_db),
):
    source = await source_svc.get_source(db, source_id)
    if not source:
        raise HTTPException(status_code=404)
    try:
        await source_svc.delete_source(db, source)
    except source_svc.SourceConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc))
