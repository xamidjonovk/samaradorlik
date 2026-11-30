import secrets
import string
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import (
    get_current_user,
    get_current_user_media,
    get_redis_client,
    require_permission,
    require_roles,
)
from app.domains.blockers.models import Blocker
from app.domains.notifications.models import UserNotificationPrefs
from app.domains.notifications.schemas import (
    UserNotificationPrefsOut,
    UserNotificationPrefsUpdate,
)
from app.domains.users.models import User, UserDevice
from app.domains.users.schemas import (
    AdminResetPasswordRequest,
    AdminResetPasswordResponse,
    UserActiveUpdate,
    UserCreate,
    UserFcmTokenUpdate,
    UserManualFcmPermissionUpdate,
    PerformanceOut,
    ProfileSelfUpdate,
    ScoreHistoryItem,
    LeaderboardEntryOut,
    UserOut,
    ImpersonatorOut,
    UserProfileOut,
    UserRoleUpdate,
    UserUpdate,
)
from app.domains.users.head_sync import require_dept_for_head, sync_head_for_user
from app.domains.users.service import revoke_all_sessions
from app.shared.audit import publisher as audit_publisher
from app.shared.audit.events import AuditEvent
from app.shared.core.rbac import Permission, Role
from app.shared.core.security import get_impersonator_id, hash_password
from app.shared.db.session import get_db
from app.shared.storage import (
    delete_object,
    get_object_stream,
    put_object,
    stat_object,
)

router = APIRouter(prefix="/users", tags=["users"])


# ---------------------------------------------------------------------------
# GET /users/search — autocomplete for assignee picker (projects-qn07)
# ---------------------------------------------------------------------------

@router.get(
    "/search",
    response_model=list[UserOut],
    summary="Fuzzy search users by full_name for assignee autocomplete",
)
async def search_users(
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return active users whose full_name, email, or username contains q.

    Intended for use by the reviewer's AssigneeAutocomplete dropdown.
    Returns at most `limit` results (default 10) ordered by full_name.
    """
    needle = f"%{q.strip().lower()}%"
    result = await db.execute(
        select(User)
        .where(
            User.deleted_at.is_(None),
            User.is_active.is_(True),
            (
                func.lower(User.full_name).like(needle)
                | func.lower(User.email).like(needle)
                | func.lower(User.username).like(needle)
            ),
        )
        .order_by(User.full_name.asc())
        .limit(limit)
    )
    return [UserOut.from_user(u) for u in result.scalars().all()]


@router.get("/me", response_model=UserProfileOut)
async def get_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await _build_profile(current_user, db)

    # Re-derive the impersonation marker from the bearer token on every call so
    # the banner survives a reload. get_current_user has already validated the
    # token, so reading the claim here is safe.
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        imp_id = get_impersonator_id(auth_header.split(" ", 1)[1])
        if imp_id:
            res = await db.execute(select(User).where(User.id == imp_id))
            admin = res.scalar_one_or_none()
            if admin:
                profile.impersonator = ImpersonatorOut.model_validate(admin)
    return profile


@router.get("/me/performance", response_model=PerformanceOut)
async def get_my_performance(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Personal performance + standing within the user's department.

    Used by the profile "Samaradorlik" tab. Milestone badges are derived on
    the client from the raw counts returned here; no achievements are persisted.
    """
    return await _build_performance(current_user, db)


# ---------------------------------------------------------------------------
# Self-service profile editing. Accounts are created by admins; here the user
# may only change their own image/full_name/birth_date/gender/contacts. Role,
# level, department, username and is_active are intentionally NOT editable here.
# ---------------------------------------------------------------------------

# Avatars are capped tighter than the generic 25MB upload limit.
AVATAR_MAX_BYTES = 5 * 1024 * 1024
_AVATAR_EXT = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


@router.patch("/me/profile", response_model=UserProfileOut)
async def update_my_profile(
    body: ProfileSelfUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.domains.districts.models import District
    from app.domains.task_sources import service as source_svc

    payload = body.model_dump(exclude_unset=True)

    # Enum -> stored string value.
    if payload.get("gender") is not None:
        payload["gender"] = payload["gender"].value

    # Uniqueness pre-checks (phone/email are unique) — give a clean 409 instead
    # of an IntegrityError 500 on commit.
    if payload.get("email"):
        dup = await db.scalar(
            select(User).where(User.email == payload["email"], User.id != current_user.id)
        )
        if dup:
            raise HTTPException(status_code=409, detail="Email already registered")
    if payload.get("phone"):
        dup = await db.scalar(
            select(User).where(User.phone == payload["phone"], User.id != current_user.id)
        )
        if dup:
            raise HTTPException(status_code=409, detail="Phone already registered")

    # Validate district FK if provided (None is allowed = clear address).
    if payload.get("address_district_id") is not None:
        exists = await db.scalar(
            select(District.id).where(
                District.id == payload["address_district_id"],
                District.is_active.is_(True),
            )
        )
        if not exists:
            raise HTTPException(status_code=400, detail="Unknown district")

    # An explicit null clears the preference.  A supplied UUID must refer to
    # an existing source, otherwise the composer would receive a dead default.
    if payload.get("default_task_source_id") is not None:
        if await source_svc.get_source(db, payload["default_task_source_id"]) is None:
            raise HTTPException(status_code=400, detail="Noma'lum topshiriq manbasi")

    for field, value in payload.items():
        setattr(current_user, field, value)
    await db.commit()
    await db.refresh(current_user)
    return await _build_profile(current_user, db)


async def _store_avatar(user: User, file: UploadFile, db: AsyncSession) -> User:
    """Validate + upload an avatar for `user` and point avatar_key at it."""
    ext = _AVATAR_EXT.get((file.content_type or "").lower())
    if not ext:
        raise HTTPException(status_code=400, detail="Avatar must be JPEG, PNG or WebP")
    data = await file.read()
    if len(data) > AVATAR_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Avatar exceeds 5MB limit")
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")

    key = f"avatars/{user.id}.{ext}"
    put_object(key=key, data=data, content_type=file.content_type)

    # Drop a previous avatar that used a different extension, if any.
    if user.avatar_key and user.avatar_key != key:
        try:
            delete_object(user.avatar_key)
        except Exception:
            pass

    user.avatar_key = key
    await db.commit()
    await db.refresh(user)
    return user


async def _clear_avatar(user: User, db: AsyncSession) -> User:
    if user.avatar_key:
        try:
            delete_object(user.avatar_key)
        except Exception:
            pass
        user.avatar_key = None
        await db.commit()
        await db.refresh(user)
    return user


@router.post("/me/avatar", response_model=UserOut)
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return UserOut.from_user(await _store_avatar(current_user, file, db))


@router.delete("/me/avatar", response_model=UserOut)
async def delete_my_avatar(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return UserOut.from_user(await _clear_avatar(current_user, db))


# ---------------------------------------------------------------------------
# Admin-side avatar management — same rules as the self-service endpoints,
# but targeting an arbitrary user from the admin user panel.
# ---------------------------------------------------------------------------


async def _get_admin_target(user_id: UUID, db: AsyncSession) -> User:
    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    return user


@router.post("/{user_id}/avatar", response_model=UserOut)
async def upload_user_avatar(
    user_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_admin_target(user_id, db)
    return UserOut.from_user(await _store_avatar(user, file, db))


@router.delete("/{user_id}/avatar", response_model=UserOut)
async def delete_user_avatar(
    user_id: UUID,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    user = await _get_admin_target(user_id, db)
    return UserOut.from_user(await _clear_avatar(user, db))


_AVATAR_MIME = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


@router.get("/{user_id}/avatar")
async def get_user_avatar(
    user_id: UUID,
    current_user: User = Depends(get_current_user_media),
    db: AsyncSession = Depends(get_db),
):
    """Stream a user's avatar through the API (minio:9000 is internal-only,
    so presigned URLs are unreachable from the browser). Uses the media auth
    dep so <img> tags authenticate via the access_token cookie."""
    result = await db.execute(select(User.avatar_key).where(User.id == user_id))
    avatar_key = result.scalar_one_or_none()
    if not avatar_key:
        raise HTTPException(status_code=404, detail="Avatar not found")

    try:
        upstream = get_object_stream(avatar_key)
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Avatar missing in storage") from exc

    def _iter_and_release():
        try:
            for chunk in upstream.stream(64 * 1024):
                yield chunk
        finally:
            upstream.close()
            upstream.release_conn()

    ext = avatar_key.rsplit(".", 1)[-1].lower()
    headers = {"Cache-Control": "private, max-age=300"}
    try:
        headers["Content-Length"] = str(stat_object(avatar_key).size)
    except Exception:
        pass
    return StreamingResponse(
        _iter_and_release(),
        media_type=_AVATAR_MIME.get(ext, "application/octet-stream"),
        headers=headers,
    )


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
    is_active: bool | None = Query(True, description="true=active only, false=inactive only, null=any"),
    include_deleted: bool = False,
    search: str | None = Query(None, min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = select(User)
    if not include_deleted:
        q = q.where(User.deleted_at.is_(None))
    if is_active is not None:
        q = q.where(User.is_active == is_active)
    if department_id:
        q = q.where(User.department_id == department_id)
    if role:
        q = q.where(User.role == role)
    if search:
        needle = f"%{search.lower()}%"
        q = q.where(
            (func.lower(User.full_name).like(needle))
            | (func.lower(User.email).like(needle))
            | (func.lower(User.username).like(needle))
        )
    result = await db.execute(q.order_by(User.level.asc(), User.full_name.asc()))
    return [UserOut.from_user(u) for u in result.scalars().all()]


@router.post("", response_model=UserOut, status_code=201)
async def create_user(
    body: UserCreate,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    existing = await db.execute(
        select(User).where(
            (User.email == body.email) | (User.username == body.username)
        )
    )
    dup = existing.scalar_one_or_none()
    if dup:
        field = "Username" if dup.username == body.username else "Email"
        raise HTTPException(status_code=409, detail=f"{field} already registered")

    user = User(
        username=body.username,
        email=body.email,
        phone=body.phone,
        full_name=body.full_name,
        hashed_password=hash_password(body.password),
        role=body.role,
        department_id=body.department_id,
        level=body.level,
        role_description=body.role_description,
        job_title=(body.job_title or "").strip() or None,
    )
    require_dept_for_head(user.role, user.department_id)
    db.add(user)
    await db.flush()  # materialize user.id before pointing a dept head_id at it
    await sync_head_for_user(db, user)
    await db.commit()
    await db.refresh(user)
    return UserOut.from_user(user)


@router.patch("/{user_id}", response_model=UserOut)
async def update_user(
    user_id: UUID,
    body: UserUpdate,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    # Only super_admin can change roles; reject loudly for non-privileged callers.
    # exclude_none would drop an explicit null, but an admin clearing the
    # user-owned description (or the job title) sends exactly that. Take those
    # fields from an exclude_unset dump; every other field keeps exclude_none
    # semantics so a stray null cannot wipe role/department_id.
    payload = body.model_dump(exclude_none=True)
    unset_aware = body.model_dump(exclude_unset=True)
    for clearable in ("role_description_self", "job_title"):
        if clearable in unset_aware:
            payload[clearable] = unset_aware[clearable]
    if "job_title" in payload and payload["job_title"] is not None:
        payload["job_title"] = payload["job_title"].strip() or None
    if "role" in payload and current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Only super_admin can change roles")
    for field, value in payload.items():
        setattr(user, field, value)
    # Sync department head_id off the user's final role/department state.
    require_dept_for_head(user.role, user.department_id)
    await sync_head_for_user(db, user)
    await db.commit()
    await db.refresh(user)
    return UserOut.from_user(user)


@router.patch("/{user_id}/active", response_model=UserOut)
async def set_user_active(
    user_id: UUID,
    body: UserActiveUpdate,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
    redis_client=Depends(get_redis_client),
):
    """Toggle is_active. Deactivation force-revokes all sessions:
    bumps token_version (kills live access tokens) and deletes every
    tracked refresh token for the user."""
    if user_id == current_user.id and body.is_active is False:
        raise HTTPException(status_code=400, detail="Cannot deactivate yourself")
    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)

    if user.is_active and not body.is_active:
        user.is_active = False
        user.token_version = (user.token_version or 0) + 1
        await revoke_all_sessions(redis_client, user.id)
    elif not user.is_active and body.is_active:
        user.is_active = True

    await db.commit()
    await db.refresh(user)
    return UserOut.from_user(user)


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
    require_dept_for_head(user.role, user.department_id)
    await sync_head_for_user(db, user)
    await db.commit()
    await db.refresh(user)
    return UserOut.from_user(user)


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
    return UserOut.from_user(user)


@router.delete("/{user_id}", status_code=204)
async def soft_delete_user(
    user_id: UUID,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
    redis_client=Depends(get_redis_client),
):
    """Soft-delete: set deleted_at=now(), deactivate, and force-revoke all
    sessions. Row preserved for FK integrity (task assignments, audit log).
    Deleted users are hidden from list endpoints by default."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)
    user.deleted_at = datetime.now(timezone.utc)
    user.is_active = False
    user.token_version = (user.token_version or 0) + 1
    await revoke_all_sessions(redis_client, user.id)
    await db.commit()


def _generate_temp_password(length: int = 12) -> str:
    """URL-safe-ish temp password: letters + digits, no ambiguous 0/O/1/l.
    `secrets.choice` for crypto-safe randomness."""
    alphabet = (
        string.ascii_uppercase.replace("O", "").replace("I", "")
        + string.ascii_lowercase.replace("l", "").replace("o", "")
        + "23456789"
    )
    return "".join(secrets.choice(alphabet) for _ in range(length))


@router.post("/{user_id}/reset-password", response_model=AdminResetPasswordResponse)
async def admin_reset_password(
    user_id: UUID,
    body: AdminResetPasswordRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
    redis_client=Depends(get_redis_client),
):
    """Admin-driven password reset (Option B from projects-oycb).

    Sets a temp password, flags `must_change_password=true`, bumps token_version
    and revokes every refresh session so the user is forced through the
    change-password screen on next login (gate lives in /auth flow)."""
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="Cannot reset your own password here")
    result = await db.execute(
        select(User).where(User.id == user_id, User.deleted_at.is_(None))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404)

    temp_password = body.temp_password or _generate_temp_password()
    user.hashed_password = hash_password(temp_password)
    user.must_change_password = True
    user.token_version = (user.token_version or 0) + 1
    await revoke_all_sessions(redis_client, user.id)

    await db.flush()
    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="user",
            entity_id=str(user.id),
            action="password_reset",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={
                "target_user_id": str(user.id),
                "target_user_email": user.email,
                "generated": body.temp_password is None,
            },
        ),
    )
    await db.commit()

    return AdminResetPasswordResponse(
        user_id=user.id,
        temp_password=temp_password,
        must_change_password=True,
    )


@router.post("/me/fcm-token")
async def update_fcm_token(
    body: UserFcmTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    current_user.fcm_token = body.fcm_token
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


@router.get("/leaderboard", response_model=list[LeaderboardEntryOut])
async def leaderboard(
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.domains.staff import service as staff_service
    from app.domains.tasks.models import Task, TaskAssignee, TaskStatus

    scope = await staff_service.reporting_scope(db, current_user)
    query = (
        select(User)
        .where(
            User.is_active == True,
            User.deleted_at.is_(None),
        )
    )
    if scope is not None:
        query = query.where(User.id.in_(scope))
    # Daraja soni kichik bo'lsa lavozim yuqori (L1 → L9). Bir daraja ichida
    # ball bo'yicha tartiblanadi.
    users = (await db.execute(
        query.order_by(User.level.asc(), User.score.desc(), User.full_name).limit(limit)
    )).scalars().all()
    ids = [u.id for u in users]
    if not ids:
        return []
    now = datetime.now(timezone.utc)
    counts = await db.execute(
        select(
            TaskAssignee.user_id,
            func.count(TaskAssignee.task_id).label("total"),
            func.count(TaskAssignee.task_id).filter(TaskAssignee.status == TaskStatus.COMPLETED).label("completed"),
            func.count(TaskAssignee.task_id).filter(TaskAssignee.status.in_([TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED])).label("in_progress"),
            func.count(TaskAssignee.task_id).filter(TaskAssignee.status.in_([TaskStatus.CREATED, TaskStatus.ASSIGNED, TaskStatus.LOCKED])).label("new"),
            func.count(TaskAssignee.task_id).filter(
                Task.deadline < now,
                TaskAssignee.status != TaskStatus.COMPLETED,
                Task.status != TaskStatus.COMPLETED,
            ).label("overdue"),
        )
        .join(Task, Task.id == TaskAssignee.task_id)
        .where(TaskAssignee.user_id.in_(ids))
        .group_by(TaskAssignee.user_id)
    )
    by_user = {row.user_id: row for row in counts.all()}
    return [
        LeaderboardEntryOut(
            id=u.id, full_name=u.full_name, department_id=u.department_id, job_title=u.job_title,
            avatar_url=f"/api/v1/users/{u.id}/avatar" if u.avatar_key else None,
            score=u.score, last_login_at=u.last_login_at,
            total_tasks=int((by_user.get(u.id).total if u.id in by_user else 0) or 0),
            completed_tasks=int((by_user.get(u.id).completed if u.id in by_user else 0) or 0),
            in_progress_tasks=int((by_user.get(u.id).in_progress if u.id in by_user else 0) or 0),
            new_tasks=int((by_user.get(u.id).new if u.id in by_user else 0) or 0),
            overdue_tasks=int((by_user.get(u.id).overdue if u.id in by_user else 0) or 0),
        )
        for u in users
    ]


async def _build_profile(user: User, db: AsyncSession) -> UserProfileOut:
    from app.domains.tasks.models import TaskAssignee, TaskFlag, TaskFlagType, TaskStatus

    done_count = await db.scalar(
        select(func.count()).select_from(TaskAssignee).where(
            TaskAssignee.user_id == user.id, TaskAssignee.status == TaskStatus.COMPLETED
        )
    )
    # "Overdue" is a TaskFlag (DELAYED) on the parent task, not a per-assignee
    # status — count assignments to the user where the parent task currently
    # has the DELAYED flag active.
    overdue_count = await db.scalar(
        select(func.count(TaskAssignee.id.distinct()))
        .select_from(TaskAssignee)
        .join(TaskFlag, TaskFlag.task_id == TaskAssignee.task_id)
        .where(
            TaskAssignee.user_id == user.id,
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
    )
    blocker_count = await db.scalar(
        select(func.count()).select_from(Blocker).where(Blocker.reporter_id == user.id)
    )

    return UserProfileOut(
        **UserOut.from_user(user).model_dump(),
        total_tasks_done=done_count or 0,
        total_tasks_overdue=overdue_count or 0,
        total_blockers_created=blocker_count or 0,
    )


# Cap the timeline so the payload stays small; the chart only needs a trend.
_SCORE_HISTORY_LIMIT = 50

# Users at or below this seniority level (1 = RAHBAR) are excluded from every
# employee rating: leaderboard, department rank/percentile and KPI reports.
_RATING_MIN_LEVEL = 1


async def _build_performance(user: User, db: AsyncSession) -> PerformanceOut:
    from app.domains.tasks.models import TaskAssignee, TaskFlag, TaskFlagType, TaskStatus
    from app.domains.users.models import ScoreHistory

    # --- Personal task aggregates -----------------------------------------
    assigned_count = await db.scalar(
        select(func.count()).select_from(TaskAssignee).where(
            TaskAssignee.user_id == user.id
        )
    ) or 0
    done_count = await db.scalar(
        select(func.count()).select_from(TaskAssignee).where(
            TaskAssignee.user_id == user.id, TaskAssignee.status == TaskStatus.COMPLETED
        )
    ) or 0
    overdue_count = await db.scalar(
        select(func.count(TaskAssignee.id.distinct()))
        .select_from(TaskAssignee)
        .join(TaskFlag, TaskFlag.task_id == TaskAssignee.task_id)
        .where(
            TaskAssignee.user_id == user.id,
            TaskFlag.flag_type == TaskFlagType.DELAYED,
            TaskFlag.resolved_at.is_(None),
        )
    ) or 0
    blocker_count = await db.scalar(
        select(func.count()).select_from(Blocker).where(Blocker.reporter_id == user.id)
    ) or 0

    completion_pct = round(done_count / assigned_count * 100, 1) if assigned_count else 0.0

    out = PerformanceOut(
        score=user.score,
        level=user.level,
        total_tasks_assigned=assigned_count,
        total_tasks_done=done_count,
        total_tasks_overdue=overdue_count,
        total_blockers_created=blocker_count,
        completion_pct=completion_pct,
        department_id=user.department_id,
    )

    # --- Department comparison --------------------------------------------
    # Level-1 (RAHBAR) users are not rated, so they get no rank/percentile and
    # are excluded from every peer set below.
    if user.department_id is not None and user.level > _RATING_MIN_LEVEL:
        # Active, non-deleted peers (includes the user) ranked by score.
        peers = (
            await db.execute(
                select(User.id, User.score).where(
                    User.department_id == user.department_id,
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                    User.level > _RATING_MIN_LEVEL,
                )
            )
        ).all()
        dept_size = len(peers)
        if dept_size:
            member_ids = [pid for pid, _ in peers]
            scores = [s or 0 for _, s in peers]
            out.dept_size = dept_size
            out.dept_avg_score = round(sum(scores) / dept_size, 1)
            # Rank: 1 + number of peers strictly ahead on score.
            ahead = sum(1 for s in scores if s > user.score)
            out.dept_rank = ahead + 1
            # Higher = better; rank 1 -> 100, last -> ~ (1/size)*100.
            out.dept_percentile = round((dept_size - out.dept_rank + 1) / dept_size * 100, 1)

            # Department-wide completion ratio (aggregate, not per-user mean).
            dept_assigned = await db.scalar(
                select(func.count()).select_from(TaskAssignee).where(
                    TaskAssignee.user_id.in_(member_ids)
                )
            ) or 0
            dept_done = await db.scalar(
                select(func.count()).select_from(TaskAssignee).where(
                    TaskAssignee.user_id.in_(member_ids),
                    TaskAssignee.status == TaskStatus.COMPLETED,
                )
            ) or 0
            out.dept_avg_completion_pct = (
                round(dept_done / dept_assigned * 100, 1) if dept_assigned else 0.0
            )

    # --- Score timeline ----------------------------------------------------
    rows = (
        await db.execute(
            select(ScoreHistory)
            .where(ScoreHistory.user_id == user.id)
            .order_by(ScoreHistory.created_at.desc())
            .limit(_SCORE_HISTORY_LIMIT)
        )
    ).scalars().all()
    # Stored newest-first for the limit; return oldest-first for the chart.
    out.score_history = [ScoreHistoryItem.model_validate(r) for r in reversed(rows)]

    return out
