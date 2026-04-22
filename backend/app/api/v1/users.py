from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.user import User, UserDevice
from app.models.user_notification_prefs import UserNotificationPrefs
from app.models.task import Task, TaskAssignee, TaskStatus
from app.models.blocker import Blocker
from app.core.security import hash_password
from app.core.rbac import Role, Permission
from app.schemas.user import (
    UserCreate,
    UserUpdate,
    UserRoleUpdate,
    UserManualFcmPermissionUpdate,
    UserFcmTokenUpdate,
    UserOut,
    UserProfileOut,
)
from app.schemas.user_notification_prefs import (
    UserNotificationPrefsOut,
    UserNotificationPrefsUpdate,
)
from app.api.v1.deps import get_current_user, require_roles, require_permission

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserProfileOut)
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _build_profile(current_user, db)


@router.get("/{user_id}/profile", response_model=UserProfileOut)
async def get_profile(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    return await _build_profile(user, db)


@router.get("", response_model=list[UserOut])
async def list_users(
    department_id: UUID | None = None,
    role: Role | None = None,
    is_active: bool = True,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(User).where(User.is_active == is_active)
    if department_id:
        q = q.where(User.department_id == department_id)
    if role:
        q = q.where(User.role == role)
    result = await db.execute(q.order_by(User.full_name))
    return [UserOut.model_validate(u) for u in result.scalars().all()]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(
    body: UserCreate,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=body.email,
        phone=body.phone,
        full_name=body.full_name,
        hashed_password=hash_password(body.password),
        role=body.role,
        department_id=body.department_id,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    body: UserUpdate,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}/role", response_model=UserOut)
async def update_role(
    user_id: UUID,
    body: UserRoleUpdate,
    current_user: User = Depends(require_roles(Role.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    user.role = body.role
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/{user_id}/manual-fcm-permission", response_model=UserOut)
async def update_manual_fcm_permission(
    user_id: UUID,
    body: UserManualFcmPermissionUpdate,
    current_user: User = Depends(require_roles(Role.SUPER_ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    user.can_send_manual_fcm = body.can_send_manual_fcm
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


@router.delete("/{user_id}", status_code=204)
async def deactivate_user(
    user_id: UUID,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    user.is_active = False  # soft delete
    await db.commit()


@router.post("/me/fcm-token")
async def update_fcm_token(
    body: UserFcmTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.fcm_token = body.fcm_token
    # Upsert device record
    result = await db.execute(
        select(UserDevice).where(
            UserDevice.user_id == current_user.id,
            UserDevice.device_type == body.device_type,
        )
    )
    device = result.scalar_one_or_none()
    if device:
        device.fcm_token = body.fcm_token
        device.is_active = True
    else:
        db.add(UserDevice(user_id=current_user.id, fcm_token=body.fcm_token, device_type=body.device_type))
    await db.commit()
    return {"ok": True}


@router.get("/me/notification-prefs", response_model=UserNotificationPrefsOut)
async def get_my_notification_prefs(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    row = await db.get(UserNotificationPrefs, current_user.id)
    if row is None:
        return UserNotificationPrefsOut()
    return UserNotificationPrefsOut.model_validate(row)


@router.put("/me/notification-prefs", response_model=UserNotificationPrefsOut)
async def put_my_notification_prefs(
    body: UserNotificationPrefsUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Both-or-neither for quiet window — single side is ambiguous for the
    # delay calc, so reject at the edge rather than guess.
    if (body.quiet_start is None) != (body.quiet_end is None):
        raise HTTPException(
            status_code=400,
            detail="quiet_start and quiet_end must be set together or both null",
        )

    row = await db.get(UserNotificationPrefs, current_user.id)
    if row is None:
        row = UserNotificationPrefs(
            user_id=current_user.id,
            quiet_start=body.quiet_start,
            quiet_end=body.quiet_end,
            muted_events=body.muted_events,
        )
        db.add(row)
    else:
        row.quiet_start = body.quiet_start
        row.quiet_end = body.quiet_end
        row.muted_events = body.muted_events

    await db.commit()
    await db.refresh(row)
    return UserNotificationPrefsOut.model_validate(row)


@router.get("/leaderboard", response_model=list[UserOut])
async def leaderboard(
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).where(User.is_active == True).order_by(User.score.desc()).limit(limit)
    )
    return [UserOut.model_validate(u) for u in result.scalars().all()]


# --- helpers ---

async def _build_profile(user: User, db: AsyncSession) -> UserProfileOut:
    done_count = await db.scalar(
        select(func.count()).select_from(TaskAssignee).where(
            TaskAssignee.user_id == user.id, TaskAssignee.status == TaskStatus.DONE
        )
    )
    overdue_count = await db.scalar(
        select(func.count()).select_from(TaskAssignee).where(
            TaskAssignee.user_id == user.id, TaskAssignee.status == TaskStatus.OVERDUE
        )
    )
    blocker_count = await db.scalar(
        select(func.count()).select_from(Blocker).where(Blocker.reporter_id == user.id)
    )

    return UserProfileOut(
        **UserOut.model_validate(user).model_dump(),
        total_tasks_done=done_count or 0,
        total_tasks_overdue=overdue_count or 0,
        total_blockers_created=blocker_count or 0,
    )
