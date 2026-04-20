from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from app.db.session import get_db
from app.models.user import User
from app.models.notification import (
    Notification,
    NotificationPreference,
    NotificationType,
    NotificationChannel,
)
from app.models.device_token import DeviceToken
from app.schemas.notification import (
    NotificationOut,
    NotificationListOut,
    PreferenceOut,
    PreferenceUpdate,
)
from app.schemas.device_token import (
    DeviceTokenRegister,
    DeviceTokenHeartbeat,
    DeviceTokenOut,
)
from app.api.v1.deps import get_current_user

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
    notif.is_read = True
    await db.commit()
    await db.refresh(notif)
    return NotificationOut.model_validate(notif)


@router.post("/read-all")
async def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(Notification)
        .where(Notification.user_id == current_user.id, Notification.is_read == False)  # noqa: E712
        .values(is_read=True)
    )
    await db.commit()
    return {"ok": True}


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
