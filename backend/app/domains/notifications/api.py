from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Role
from app.domains.notifications.models import (
    DeviceToken,
    Notification,
    NotificationChannel,
    NotificationPreference,
    NotificationType,
)
from app.domains.notifications.schemas import (
    AdminNotificationListOut,
    AdminNotificationOut,
    DeviceTokenHeartbeat,
    DeviceTokenOut,
    DeviceTokenRegister,
    NotificationListOut,
    NotificationOut,
    PreferenceOut,
    PreferenceUpdate,
)
from app.domains.notifications.service import enqueue_push
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=NotificationListOut)
async def list_notifications(
    page: int = 1,
    page_size: int = 20,
    unread_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    base = select(Notification).where(Notification.user_id == current_user.id)
    if unread_only:
        base = base.where(Notification.is_read == False)  # noqa: E712

    total = await db.scalar(
        select(func.count()).select_from(base.subquery())
    )
    unread = await db.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == current_user.id,
            Notification.is_read == False,  # noqa: E712
        )
    )

    q = base.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(q)
    items = [NotificationOut.model_validate(n) for n in result.scalars().all()]

    return NotificationListOut(
        items=items,
        total=total or 0,
        unread=unread or 0,
        page=page,
        page_size=page_size,
    )


@router.post("/{notification_id}/read", response_model=NotificationOut)
async def mark_read(
    notification_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == current_user.id,
        )
    )
    notif = result.scalar_one_or_none()
    if not notif:
        raise HTTPException(status_code=404)
    if not notif.is_read:
        notif.is_read = True
        notif.read_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.post("/read-all")
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read == False)  # noqa: E712
        .values(is_read=True, read_at=now)
    )
    await db.commit()
    return {"ok": True}


# --- Admin audit log (super_admin) -----------------------------------------


@router.get("/admin/log", response_model=AdminNotificationListOut)
async def admin_notification_log(
    page: int = 1,
    page_size: int = 30,
    user_id: UUID | None = None,
    event_type: NotificationType | None = None,
    is_read: bool | None = None,
    category: str | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Super-admin view of all in-app notifications with read/unread + recipient info.

    `category` partitions rows into 'manual' (manual.broadcast only) and
    'auto' (everything else). Ignored if `event_type` is also given.
    """
    if current_user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="super_admin required")

    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    if category not in (None, "manual", "auto"):
        raise HTTPException(status_code=400, detail="category must be 'manual' or 'auto'")

    base = select(Notification, User).join(User, Notification.user_id == User.id)
    if user_id is not None:
        base = base.where(Notification.user_id == user_id)
    if event_type is not None:
        base = base.where(Notification.type == event_type)
    elif category == "manual":
        base = base.where(Notification.type == NotificationType.MANUAL_BROADCAST)
    elif category == "auto":
        base = base.where(Notification.type != NotificationType.MANUAL_BROADCAST)
    if is_read is not None:
        base = base.where(Notification.is_read == is_read)

    count_q = select(func.count(Notification.id))
    if user_id is not None:
        count_q = count_q.where(Notification.user_id == user_id)
    if event_type is not None:
        count_q = count_q.where(Notification.type == event_type)
    elif category == "manual":
        count_q = count_q.where(Notification.type == NotificationType.MANUAL_BROADCAST)
    elif category == "auto":
        count_q = count_q.where(Notification.type != NotificationType.MANUAL_BROADCAST)
    if is_read is not None:
        count_q = count_q.where(Notification.is_read == is_read)

    total = await db.scalar(count_q) or 0
    read_count = await db.scalar(
        select(func.count(Notification.id)).where(Notification.is_read == True)  # noqa: E712
    ) or 0
    unread_count = await db.scalar(
        select(func.count(Notification.id)).where(Notification.is_read == False)  # noqa: E712
    ) or 0

    q = (
        base.order_by(Notification.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await db.execute(q)
    rows = result.all()

    items = [
        AdminNotificationOut(
            id=n.id,
            user_id=n.user_id,
            user_full_name=u.full_name,
            user_email=u.email,
            type=n.type,
            title=n.title,
            body=n.body,
            is_read=n.is_read,
            read_at=n.read_at,
            channel=n.channel,
            created_at=n.created_at,
        )
        for (n, u) in rows
    ]

    return AdminNotificationListOut(
        items=items,
        total=total,
        read=read_count,
        unread=unread_count,
        page=page,
        page_size=page_size,
    )


@router.get("/preferences", response_model=list[PreferenceOut])
async def list_preferences(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(NotificationPreference).where(NotificationPreference.user_id == current_user.id)
    )
    return [PreferenceOut.model_validate(p) for p in result.scalars().all()]


@router.patch("/preferences", response_model=PreferenceOut)
async def update_preference(
    body: PreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # DEADLINE_MISSED cannot be disabled (TZ §7 callout)
    if body.event_type == NotificationType.DEADLINE_MISSED and not body.enabled:
        raise HTTPException(status_code=400, detail="Deadline missed notifications are mandatory")

    result = await db.execute(
        select(NotificationPreference).where(
            NotificationPreference.user_id == current_user.id,
            NotificationPreference.event_type == body.event_type,
            NotificationPreference.channel == body.channel,
        )
    )
    pref = result.scalar_one_or_none()
    if pref:
        pref.enabled = body.enabled
    else:
        pref = NotificationPreference(
            user_id=current_user.id,
            event_type=body.event_type,
            channel=body.channel,
            enabled=body.enabled,
        )
        db.add(pref)
    await db.commit()
    await db.refresh(pref)
    return PreferenceOut.model_validate(pref)


# --- Device token registry (projects-5mu) -----------------------------------


@router.post("/devices", response_model=DeviceTokenOut, status_code=201)
async def register_device(
    body: DeviceTokenRegister,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register or upsert a mobile FCM device token for current user.

    Tokens are globally unique per FCM: if the same token is already bound to
    another user (device handed over / reinstall), we re-bind to current user
    rather than 409 — matches FCM's own token lifecycle.
    """
    result = await db.execute(
        select(DeviceToken).where(DeviceToken.fcm_token == body.fcm_token)
    )
    device = result.scalar_one_or_none()

    if device:
        device.user_id = current_user.id
        device.platform = body.platform
        device.app_version = body.app_version
        device.last_seen_at = datetime.now(timezone.utc)
        device.revoked_at = None
    else:
        device = DeviceToken(
            user_id=current_user.id,
            platform=body.platform,
            fcm_token=body.fcm_token,
            app_version=body.app_version,
        )
        db.add(device)

    await db.commit()
    await db.refresh(device)
    return DeviceTokenOut.model_validate(device)


@router.patch("/devices/{device_id}/heartbeat", response_model=DeviceTokenOut)
async def heartbeat_device(
    device_id: UUID,
    body: DeviceTokenHeartbeat,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(DeviceToken).where(
            DeviceToken.id == device_id,
            DeviceToken.user_id == current_user.id,
        )
    )
    device = result.scalar_one_or_none()
    if not device or device.revoked_at is not None:
        raise HTTPException(status_code=404)

    device.last_seen_at = datetime.now(timezone.utc)
    if body.app_version is not None:
        device.app_version = body.app_version

    await db.commit()
    await db.refresh(device)
    return DeviceTokenOut.model_validate(device)


@router.delete("/devices/{device_id}", status_code=204)
async def unregister_device(
    device_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(DeviceToken).where(
            DeviceToken.id == device_id,
            DeviceToken.user_id == current_user.id,
        )
    )
    device = result.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=404)

    if device.revoked_at is None:
        device.revoked_at = datetime.now(timezone.utc)
        await db.commit()


# --- Manual FCM broadcast (projects-3w0) -----------------------------------


class ManualSendRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=2000)
    user_ids: list[UUID] = Field(default_factory=list)
    department_ids: list[UUID] = Field(default_factory=list)
    data: dict | None = None


class ManualSendResponse(BaseModel):
    recipient_count: int
    user_ids: list[UUID]


def _require_manual_fcm(user: User) -> None:
    if user.role == Role.SUPER_ADMIN or user.can_send_manual_fcm:
        return
    raise HTTPException(status_code=403, detail="Manual FCM permission required")


@router.post("/manual-send", response_model=ManualSendResponse)
async def manual_send(
    body: ManualSendRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fan out a manual push to explicit users + all members of given departments.

    Recipients are deduped across both lists. Each recipient is enqueued via
    `send_push_task` with event_type='manual.broadcast' so the Celery worker
    handles the FCM call (and any policy/quiet-hours the admin has set for
    manual.broadcast).
    """
    _require_manual_fcm(current_user)

    if not body.user_ids and not body.department_ids:
        raise HTTPException(
            status_code=400,
            detail="At least one of user_ids or department_ids is required",
        )

    recipient_ids: set[UUID] = set(body.user_ids)

    if body.department_ids:
        res = await db.execute(
            select(User.id).where(
                User.department_id.in_(body.department_ids),
                User.is_active == True,  # noqa: E712
            )
        )
        for (uid,) in res.all():
            recipient_ids.add(uid)

    if body.user_ids:
        # Validate supplied user_ids exist & are active — filter silently otherwise.
        res = await db.execute(
            select(User.id).where(
                User.id.in_(body.user_ids),
                User.is_active == True,  # noqa: E712
            )
        )
        valid = {uid for (uid,) in res.all()}
        # Drop any explicit user_ids that aren't active (but keep dept-sourced).
        dropped = set(body.user_ids) - valid
        recipient_ids -= dropped

    if not recipient_ids:
        raise HTTPException(status_code=400, detail="No active recipients resolved")

    extra = dict(body.data or {})
    extra.setdefault("sender_id", str(current_user.id))

    notif_by_uid: dict[UUID, Notification] = {}
    for uid in recipient_ids:
        notif = Notification(
            user_id=uid,
            type=NotificationType.MANUAL_BROADCAST,
            title=body.title,
            body=body.body,
            data=extra,
            channel=NotificationChannel.IN_APP,
        )
        db.add(notif)
        notif_by_uid[uid] = notif
    await db.commit()

    # Forward each recipient's stored Notification.id inside the FCM data
    # block so the Android client uses the same row id whether the message
    # arrives via push (cache writer) or via the /notifications list fetch.
    # Without it the two paths produced separate Room rows with different
    # ids and the inbox showed every notification twice.
    for uid in recipient_ids:
        notif = notif_by_uid[uid]
        per_recipient_data = {**extra, "id": str(notif.id)}
        enqueue_push(
            user_id=uid,
            event_type="manual.broadcast",
            title=body.title,
            body=body.body,
            data=per_recipient_data,
            source="manual",
            sender_id=current_user.id,
        )

    return ManualSendResponse(
        recipient_count=len(recipient_ids),
        user_ids=sorted(recipient_ids, key=str),
    )
