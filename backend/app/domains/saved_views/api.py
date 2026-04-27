"""TZ §8: saved Kanban views per user."""

from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.domains.saved_views.models import SavedView
from app.domains.saved_views.schemas import SavedViewCreate, SavedViewOut, SavedViewUpdate
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/saved-views", tags=["saved-views"])


async def _get_owned(db: AsyncSession, view_id: UUID, user: User) -> SavedView:
    result = await db.execute(
        select(SavedView).where(SavedView.id == view_id, SavedView.user_id == user.id)
    )
    view = result.scalar_one_or_none()
    if view is None:
        raise HTTPException(status_code=404, detail="Saved view not found")
    return view


@router.get("", response_model=List[SavedViewOut])
async def list_saved_views(
    scope: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = select(SavedView).where(SavedView.user_id == current_user.id)
    if scope:
        q = q.where(SavedView.scope == scope)
    q = q.order_by(SavedView.created_at.asc())
    result = await db.execute(q)
    return [SavedViewOut.model_validate(v) for v in result.scalars().all()]


@router.post("", response_model=SavedViewOut, status_code=status.HTTP_201_CREATED)
async def create_saved_view(
    body: SavedViewCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    view = SavedView(
        user_id=current_user.id,
        scope=body.scope,
        name=body.name,
        config=body.config,
    )
    db.add(view)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="A view with this name already exists")
    await db.refresh(view)
    return SavedViewOut.model_validate(view)


@router.patch("/{view_id}", response_model=SavedViewOut)
async def update_saved_view(
    view_id: UUID,
    body: SavedViewUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    view = await _get_owned(db, view_id, current_user)
    updates = body.model_dump(exclude_none=True)
    for field, value in updates.items():
        setattr(view, field, value)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="A view with this name already exists")
    await db.refresh(view)
    return SavedViewOut.model_validate(view)


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_view(
    view_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    view = await _get_owned(db, view_id, current_user)
    await db.delete(view)
    await db.commit()
