from datetime import date as date_type, datetime, timedelta, timezone
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.shared.db.session import get_db
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.auth.models import TokenPolicy, TOKEN_POLICY_SINGLETON_ID
from app.domains.auth.policy import invalidate_cache as invalidate_token_policy_cache
from app.domains.auth.schemas import TokenPolicyOut, TokenPolicyUpdate
from app.shared.core.config import settings
from app.shared.core.rbac import Permission, Role
from app.domains.audit.models import AuditLog
from app.domains.departments.models import Department
from app.domains.calendar.models import (
    DepartmentHolidayOverride,
    DepartmentWorkConfig,
    DeptHolidayOverrideKind,
    SystemConfig,
    Holiday,
    SYSTEM_CONFIG_SINGLETON_ID,
)
from app.domains.notifications.models import (
    NotificationPolicy,
    NotificationSendLog,
    NotificationSendOutcome,
    NotificationSendSource,
)

from app.domains.tasks import escalation as escalation_svc
from app.domains.tasks.models import GranteeType, TaskHistoryGlobalGrant
from app.domains.users.models import User
from app.domains.users.schemas import UserOut

from app.domains.calendar.schemas import (
    DepartmentHolidayOverrideCreate,
    DepartmentHolidayOverrideOut,
    DepartmentWorkConfigOut,
    DepartmentWorkConfigUpdate,
    SystemConfigOut,
    SystemConfigUpdate,
    HolidayCreate,
    HolidayOut,
)
from app.domains.notifications.schemas import (
    NotificationPolicyOut,
    NotificationPolicyUpdate,
    EventTypeBreakdown,
    NotificationSendLogListOut,
    NotificationSendLogOut,
    NotificationSendMetricsOut,
)
from app.domains.tasks.schemas import (
    TaskHistoryGlobalGrantCreate,
    TaskHistoryGlobalGrantOut,
)

router = APIRouter(prefix="/admin", tags=["admin"])

# Async FastAPI dependency — uses DB-backed permission resolver
_require_settings = require_permission(Permission.ADMIN_SETTINGS)
_require_admin_users_dep = require_permission(Permission.ADMIN_USERS)

async def _get_or_create_config(db: AsyncSession) -> SystemConfig:
    result = await db.execute(select(SystemConfig).where(SystemConfig.id == SYSTEM_CONFIG_SINGLETON_ID))
    cfg = result.scalar_one_or_none()
    if cfg is None:
        cfg = SystemConfig(id=SYSTEM_CONFIG_SINGLETON_ID)
        db.add(cfg)
        await db.flush()
    return cfg

@router.get("/system-config", response_model=SystemConfigOut)
async def get_system_config(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    cfg = await _get_or_create_config(db)
    await db.commit()
    return SystemConfigOut.model_validate(cfg)

@router.put("/system-config", response_model=SystemConfigOut)
async def update_system_config(
    body: SystemConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    if body.work_end_hour <= body.work_start_hour:
        raise HTTPException(status_code=400, detail="work_end_hour must be > work_start_hour")

    cfg = await _get_or_create_config(db)
    cfg.work_start_hour = body.work_start_hour
    cfg.work_end_hour = body.work_end_hour
    cfg.work_days = body.work_days
    cfg.timezone = body.timezone
    await db.commit()
    await db.refresh(cfg)
    return SystemConfigOut.model_validate(cfg)

async def _get_or_create_token_policy(db: AsyncSession) -> TokenPolicy:
    result = await db.execute(
        select(TokenPolicy).where(TokenPolicy.id == TOKEN_POLICY_SINGLETON_ID)
    )
    policy = result.scalar_one_or_none()
    if policy is None:
        # Seed from the env constants so a fresh DB matches pre-migration behaviour.
        policy = TokenPolicy(
            id=TOKEN_POLICY_SINGLETON_ID,
            access_token_ttl_min=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            refresh_token_ttl_days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
            mobile_refresh_ttl_days=settings.MOBILE_REFRESH_TOKEN_EXPIRE_DAYS,
        )
        db.add(policy)
        await db.flush()
    return policy


def _token_policy_out(policy: TokenPolicy) -> TokenPolicyOut:
    # Merge the editable DB values with the fixed (env-constant) security-token
    # lifetimes so the admin panel shows the complete picture, read-only.
    return TokenPolicyOut(
        access_token_ttl_min=policy.access_token_ttl_min,
        refresh_token_ttl_days=policy.refresh_token_ttl_days,
        mobile_refresh_ttl_days=policy.mobile_refresh_ttl_days,
        updated_at=policy.updated_at,
        bootstrap_ttl_min=settings.BOOTSTRAP_TOKEN_EXPIRE_MINUTES,
        password_change_ttl_min=settings.PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES,
    )


@router.get("/token-policy", response_model=TokenPolicyOut)
async def get_token_policy(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    """Read the admin-controllable session token TTLs (access + refresh).

    Read-only: if the singleton row is somehow missing (migration seeds it), we
    return the env-constant defaults rather than INSERT here — a GET must not
    write, and two concurrent first-reads inserting id=1 would collide."""
    result = await db.execute(
        select(TokenPolicy).where(TokenPolicy.id == TOKEN_POLICY_SINGLETON_ID)
    )
    policy = result.scalar_one_or_none()
    if policy is None:
        return TokenPolicyOut(
            access_token_ttl_min=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
            refresh_token_ttl_days=settings.REFRESH_TOKEN_EXPIRE_DAYS,
            mobile_refresh_ttl_days=settings.MOBILE_REFRESH_TOKEN_EXPIRE_DAYS,
            updated_at=None,
            bootstrap_ttl_min=settings.BOOTSTRAP_TOKEN_EXPIRE_MINUTES,
            password_change_ttl_min=settings.PASSWORD_CHANGE_TOKEN_EXPIRE_MINUTES,
        )
    return _token_policy_out(policy)


@router.put("/token-policy", response_model=TokenPolicyOut)
async def update_token_policy(
    body: TokenPolicyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    """Update session token TTLs. Applies to newly-issued tokens only; existing
    tokens keep the lifetime they were minted with. Use a per-user token_version
    bump (POST /users/{id}/revoke-sessions) for an immediate kill-switch."""
    policy = await _get_or_create_token_policy(db)
    policy.access_token_ttl_min = body.access_token_ttl_min
    policy.refresh_token_ttl_days = body.refresh_token_ttl_days
    policy.mobile_refresh_ttl_days = body.mobile_refresh_ttl_days
    await db.commit()
    await db.refresh(policy)
    # Drop the loader cache so the change takes effect on the next login/refresh.
    invalidate_token_policy_cache()
    return _token_policy_out(policy)


@router.get("/holidays", response_model=List[HolidayOut])
async def list_holidays(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    result = await db.execute(select(Holiday).order_by(Holiday.holiday_date))
    return [HolidayOut.model_validate(h) for h in result.scalars().all()]

@router.post("/holidays", response_model=HolidayOut, status_code=status.HTTP_201_CREATED)
async def create_holiday(
    body: HolidayCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    existing = await db.execute(select(Holiday).where(Holiday.holiday_date == body.holiday_date))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Holiday for this date already exists")
    h = Holiday(holiday_date=body.holiday_date, name=body.name, is_recurring=body.is_recurring)
    db.add(h)
    await db.commit()
    await db.refresh(h)
    return HolidayOut.model_validate(h)

@router.delete("/holidays/{holiday_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_holiday(
    holiday_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    result = await db.execute(select(Holiday).where(Holiday.id == holiday_id))
    h = result.scalar_one_or_none()
    if not h:
        raise HTTPException(status_code=404)
    await db.delete(h)
    await db.commit()

# ---------------- Per-department calendar overrides ----------------

async def _require_dept(db: AsyncSession, department_id: UUID) -> Department:
    res = await db.execute(select(Department).where(Department.id == department_id))
    dept = res.scalar_one_or_none()
    if dept is None:
        raise HTTPException(status_code=404, detail="Department not found")
    return dept

@router.get(
    "/departments/{department_id}/work-config",
    response_model=DepartmentWorkConfigOut,
)
async def get_department_work_config(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        return DepartmentWorkConfigOut(
            department_id=department_id,
            work_start_hour=None,
            work_end_hour=None,
            work_days=None,
            timezone=None,
            updated_at=None,
        )
    return DepartmentWorkConfigOut.model_validate(ov)

@router.put(
    "/departments/{department_id}/work-config",
    response_model=DepartmentWorkConfigOut,
)
async def upsert_department_work_config(
    department_id: UUID,
    body: DepartmentWorkConfigUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)

    if (
        body.work_start_hour is not None
        and body.work_end_hour is not None
        and body.work_end_hour <= body.work_start_hour
    ):
        raise HTTPException(
            status_code=400, detail="work_end_hour must be > work_start_hour"
        )

    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        ov = DepartmentWorkConfig(department_id=department_id)
        db.add(ov)

    ov.work_start_hour = body.work_start_hour
    ov.work_end_hour = body.work_end_hour
    ov.work_days = body.work_days
    ov.timezone = body.timezone

    await db.commit()
    await db.refresh(ov)
    return DepartmentWorkConfigOut.model_validate(ov)

@router.delete(
    "/departments/{department_id}/work-config",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def clear_department_work_config(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentWorkConfig).where(
            DepartmentWorkConfig.department_id == department_id
        )
    )
    ov = res.scalar_one_or_none()
    if ov is not None:
        await db.delete(ov)
        await db.commit()

@router.get(
    "/departments/{department_id}/holidays",
    response_model=List[DepartmentHolidayOverrideOut],
)
async def list_department_holiday_overrides(
    department_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentHolidayOverride)
        .where(DepartmentHolidayOverride.department_id == department_id)
        .order_by(DepartmentHolidayOverride.holiday_date)
    )
    return [DepartmentHolidayOverrideOut.model_validate(o) for o in res.scalars().all()]

@router.post(
    "/departments/{department_id}/holidays",
    response_model=DepartmentHolidayOverrideOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_department_holiday_override(
    department_id: UUID,
    body: DepartmentHolidayOverrideCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)

    dup = await db.execute(
        select(DepartmentHolidayOverride).where(
            and_(
                DepartmentHolidayOverride.department_id == department_id,
                DepartmentHolidayOverride.holiday_date == body.holiday_date,
                DepartmentHolidayOverride.kind == body.kind,
            )
        )
    )
    if dup.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=409,
            detail="Override already exists for this (department, date, kind)",
        )

    ov = DepartmentHolidayOverride(
        department_id=department_id,
        holiday_date=body.holiday_date,
        kind=body.kind,
        name=body.name,
    )
    db.add(ov)
    await db.commit()
    await db.refresh(ov)
    return DepartmentHolidayOverrideOut.model_validate(ov)

@router.delete(
    "/departments/{department_id}/holidays/{holiday_date}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_department_holiday_override(
    department_id: UUID,
    holiday_date: date_type,
    kind: DeptHolidayOverrideKind = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    await _require_dept(db, department_id)
    res = await db.execute(
        select(DepartmentHolidayOverride).where(
            and_(
                DepartmentHolidayOverride.department_id == department_id,
                DepartmentHolidayOverride.holiday_date == holiday_date,
                DepartmentHolidayOverride.kind == kind,
            )
        )
    )
    ov = res.scalar_one_or_none()
    if ov is None:
        raise HTTPException(status_code=404, detail="Override not found")
    await db.delete(ov)
    await db.commit()

# ---------------- Notification policies ----------------

def _policy_snapshot(p: NotificationPolicy) -> dict:
    return {
        "event_type": p.event_type,
        "enabled": p.enabled,
        "priority": p.priority.value,
        "ttl_seconds": p.ttl_seconds,
        "android_channel_id": p.android_channel_id,
        "ios_interruption_level": p.ios_interruption_level.value,
        "require_biometric_unlock": p.require_biometric_unlock,
        "quiet_hours_start": p.quiet_hours_start,
        "quiet_hours_end": p.quiet_hours_end,
        "quiet_hours_respect": p.quiet_hours_respect,
    }

def _last_modifier_email_subq():
    return (
        select(AuditLog.user_email)
        .where(
            AuditLog.entity_type == "notification_policy",
            AuditLog.entity_id == NotificationPolicy.event_type,
        )
        .order_by(AuditLog.created_at.desc())
        .limit(1)
        .correlate(NotificationPolicy)
        .scalar_subquery()
    )

def _policy_out(p: NotificationPolicy, last_email: str | None) -> NotificationPolicyOut:
    out = NotificationPolicyOut.model_validate(p)
    out.last_modified_by_email = last_email
    return out

@router.get("/notification-policies", response_model=List[NotificationPolicyOut])
async def list_notification_policies(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    res = await db.execute(
        select(NotificationPolicy, _last_modifier_email_subq().label("last_email"))
        .order_by(NotificationPolicy.event_type)
    )
    return [_policy_out(p, last_email) for p, last_email in res.all()]

@router.get(
    "/notification-policies/{event_type}",
    response_model=NotificationPolicyOut,
)
async def get_notification_policy(
    event_type: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    
    res = await db.execute(
        select(NotificationPolicy, _last_modifier_email_subq().label("last_email"))
        .where(NotificationPolicy.event_type == event_type)
    )
    row = res.one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    p, last_email = row
    return _policy_out(p, last_email)

@router.put(
    "/notification-policies/{event_type}",
    response_model=NotificationPolicyOut,
)
async def upsert_notification_policy(
    event_type: str,
    body: NotificationPolicyUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_settings),
):
    

    res = await db.execute(
        select(NotificationPolicy).where(NotificationPolicy.event_type == event_type)
    )
    p = res.scalar_one_or_none()
    created = p is None
    old_snapshot = None if created else _policy_snapshot(p)

    if created:
        p = NotificationPolicy(event_type=event_type)
        db.add(p)

    p.enabled = body.enabled
    p.priority = body.priority
    p.ttl_seconds = body.ttl_seconds
    p.android_channel_id = body.android_channel_id
    p.ios_interruption_level = body.ios_interruption_level
    p.require_biometric_unlock = body.require_biometric_unlock
    p.quiet_hours_start = body.quiet_hours_start
    p.quiet_hours_end = body.quiet_hours_end
    p.quiet_hours_respect = body.quiet_hours_respect

    await db.flush()
    new_snapshot = _policy_snapshot(p)

    db.add(
        AuditLog(
            entity_type="notification_policy",
            entity_id=event_type,
            action="created" if created else "updated",
            old_data=old_snapshot,
            new_data=new_snapshot,
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )

    await db.commit()
    await db.refresh(p)
    return _policy_out(p, current_user.email)

# ---------------- Notification send log + monitoring (projects-nk1) ----------

def _require_super_admin(user: User) -> None:
    if user.role != Role.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="super_admin required")

def _row_to_send_log_out(
    row: NotificationSendLog,
    sender: User | None,
    recipient: User | None,
) -> NotificationSendLogOut:
    return NotificationSendLogOut(
        id=row.id,
        event_type=row.event_type,
        source=row.source,
        sender_id=row.sender_id,
        sender_email=sender.email if sender else None,
        sender_full_name=sender.full_name if sender else None,
        recipient_user_id=row.recipient_user_id,
        recipient_email=recipient.email if recipient else None,
        recipient_full_name=recipient.full_name if recipient else None,
        recipient_count=row.recipient_count,
        success_count=row.success_count,
        failed_count=row.failed_count,
        revoked_count=row.revoked_count,
        outcome=row.outcome,
        skip_reason=row.skip_reason,
        delayed_seconds=row.delayed_seconds,
        error_summary=row.error_summary,
        triggered_at=row.triggered_at,
    )

@router.get(
    "/notification-sends",
    response_model=NotificationSendLogListOut,
)
async def list_notification_sends(
    page: int = 1,
    page_size: int = 30,
    event_type: str | None = None,
    source: NotificationSendSource | None = None,
    outcome: NotificationSendOutcome | None = None,
    sender_id: UUID | None = None,
    recipient_user_id: UUID | None = None,
    since_hours: int | None = Query(default=None, ge=1, le=24 * 30),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Paginated FCM send audit log (super_admin)."""
    _require_super_admin(current_user)

    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)

    Sender = aliased(User)
    Recipient = aliased(User)

    base = (
        select(NotificationSendLog, Sender, Recipient)
        .outerjoin(Sender, NotificationSendLog.sender_id == Sender.id)
        .outerjoin(Recipient, NotificationSendLog.recipient_user_id == Recipient.id)
    )
    count_q = select(func.count(NotificationSendLog.id))

    filters = []
    if event_type:
        filters.append(NotificationSendLog.event_type == event_type)
    if source is not None:
        filters.append(NotificationSendLog.source == source)
    if outcome is not None:
        filters.append(NotificationSendLog.outcome == outcome)
    if sender_id is not None:
        filters.append(NotificationSendLog.sender_id == sender_id)
    if recipient_user_id is not None:
        filters.append(NotificationSendLog.recipient_user_id == recipient_user_id)
    if since_hours is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=since_hours)
        filters.append(NotificationSendLog.triggered_at >= cutoff)

    if filters:
        base = base.where(*filters)
        count_q = count_q.where(*filters)

    total = await db.scalar(count_q) or 0

    q = (
        base.order_by(NotificationSendLog.triggered_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(q)).all()

    items = [_row_to_send_log_out(log, sender, recipient) for (log, sender, recipient) in rows]

    return NotificationSendLogListOut(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )

@router.get(
    "/notification-sends/metrics",
    response_model=NotificationSendMetricsOut,
)
async def notification_send_metrics(
    window_hours: int = Query(default=24, ge=1, le=24 * 30),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """FCM pipeline health snapshot for super_admin dashboard."""
    _require_super_admin(current_user)

    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    base = NotificationSendLog
    in_window = base.triggered_at >= cutoff

    delivered_outcomes = (
        NotificationSendOutcome.SENT,
        NotificationSendOutcome.PARTIAL,
    )

    totals = (
        await db.execute(
            select(
                func.count(base.id),
                func.coalesce(func.sum(base.recipient_count), 0),
                func.coalesce(func.sum(base.success_count), 0),
                func.coalesce(func.sum(base.failed_count), 0),
                func.coalesce(func.sum(base.revoked_count), 0),
                func.coalesce(
                    func.sum(case((base.outcome.in_(delivered_outcomes), 1), else_=0)), 0
                ),
                func.coalesce(
                    func.sum(case((base.outcome == NotificationSendOutcome.FAILED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((base.outcome == NotificationSendOutcome.SKIPPED, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((base.outcome == NotificationSendOutcome.NO_DEVICES, 1), else_=0)),
                    0,
                ),
                func.coalesce(
                    func.sum(case((base.skip_reason == "quiet_hours", 1), else_=0)), 0
                ),
            ).where(in_window)
        )
    ).one()

    (
        total_sends,
        total_recipients,
        total_success,
        total_failed_tokens,
        total_revoked,
        delivered,
        failed,
        skipped,
        no_devices,
        quiet_hours_skips,
    ) = totals

    denom = max(total_sends - skipped - no_devices, 0)
    failure_rate = (failed / denom) if denom > 0 else 0.0
    revoked_rate = (total_revoked / total_recipients) if total_recipients else 0.0

    breakdown_q = (
        select(
            base.event_type,
            func.count(base.id).label("sends"),
            func.coalesce(func.sum(base.success_count), 0).label("success"),
            func.coalesce(func.sum(base.failed_count), 0).label("failed"),
            func.coalesce(func.sum(base.revoked_count), 0).label("revoked"),
        )
        .where(
            in_window,
            base.outcome.in_(
                (NotificationSendOutcome.FAILED, NotificationSendOutcome.PARTIAL)
            ),
        )
        .group_by(base.event_type)
        .order_by(desc("failed"))
        .limit(5)
    )
    breakdown_rows = (await db.execute(breakdown_q)).all()
    top_failing = [
        EventTypeBreakdown(
            event_type=r.event_type,
            sends=int(r.sends),
            success=int(r.success),
            failed=int(r.failed),
            revoked=int(r.revoked),
        )
        for r in breakdown_rows
    ]

    Sender = aliased(User)
    Recipient = aliased(User)
    recent_q = (
        select(base, Sender, Recipient)
        .outerjoin(Sender, base.sender_id == Sender.id)
        .outerjoin(Recipient, base.recipient_user_id == Recipient.id)
        .where(
            in_window,
            base.outcome.in_(
                (NotificationSendOutcome.FAILED, NotificationSendOutcome.PARTIAL)
            ),
        )
        .order_by(base.triggered_at.desc())
        .limit(10)
    )
    recent_rows = (await db.execute(recent_q)).all()
    recent_failures = [
        _row_to_send_log_out(log, sender, recipient)
        for (log, sender, recipient) in recent_rows
    ]

    return NotificationSendMetricsOut(
        window_hours=window_hours,
        total_sends=int(total_sends),
        delivered=int(delivered),
        failed=int(failed),
        skipped=int(skipped),
        no_devices=int(no_devices),
        quiet_hours_skips=int(quiet_hours_skips),
        revoked_tokens=int(total_revoked),
        failure_rate=round(failure_rate, 4),
        revoked_token_rate=round(revoked_rate, 4),
        top_failing_events=top_failing,
        recent_failures=recent_failures,
    )


# ---------------- Assignment lock unlock (TASK_FLOW.md §10) ----------------




@router.post(
    "/users/{user_id}/unlock-assignments",
    response_model=UserOut,
)
async def unlock_user_assignments(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(_require_admin_users_dep),
):
    """TASK_FLOW.md §10: clear repeat-offender assignment lock manually.

    Auto-lock fires when ESCALATION_REPEAT_LIMIT active escalations are seen
    on the user's tasks; only an admin can release it. Returns 409 if the
    user is not currently locked so the UI can refresh stale state.
    """

    res = await db.execute(select(User).where(User.id == user_id))
    user = res.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if not user.assignment_locked:
        raise HTTPException(status_code=409, detail="User is not locked")

    old = {
        "assignment_locked": True,
        "locked_at": user.locked_at.isoformat() if user.locked_at else None,
        "locked_reason": user.locked_reason,
    }
    escalation_svc.unlock_user_assignments(user)

    db.add(
        AuditLog(
            entity_type="user",
            entity_id=str(user.id),
            action="assignment_unlocked",
            old_data=old,
            new_data={"assignment_locked": False},
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()
    await db.refresh(user)
    return UserOut.model_validate(user)


# ---- projects-g8yb: system-wide task-history grants ------------------------
#
# Admin grants a user or role access to the history of EVERY task. Per-task
# overrides (TaskHistoryGrant + the drawer dialog) stay as the narrow path
# for task creators; this surface is the broad one used by SUPER_ADMIN to
# delegate audit access without per-task bookkeeping.

_ROLE_LABEL_UZ: dict[str, str] = {
    Role.SUPER_ADMIN.value: "Super admin",
    Role.RAHBAR.value: "Rahbar",
    Role.BOLIM_BOSHLIGHI.value: "Bo'lim boshlig'i",
    Role.XODIM.value: "Xodim",
    Role.KUZATUVCHI.value: "Kuzatuvchi",
}


def _role_label(value: str) -> str:
    return _ROLE_LABEL_UZ.get(value, value)


async def _serialize_global_grant(
    db: AsyncSession, grant: TaskHistoryGlobalGrant,
) -> TaskHistoryGlobalGrantOut:
    granter = (
        await db.execute(select(User).where(User.id == grant.granted_by))
    ).scalar_one_or_none()
    grantee_label = grant.grantee_id
    grantee_email: str | None = None
    if grant.grantee_type == GranteeType.USER:
        try:
            uid = UUID(grant.grantee_id)
        except ValueError:
            uid = None
        if uid is not None:
            user = (
                await db.execute(select(User).where(User.id == uid))
            ).scalar_one_or_none()
            if user is not None:
                grantee_label = user.full_name
                grantee_email = user.email
    else:
        grantee_label = _role_label(grant.grantee_id)
    return TaskHistoryGlobalGrantOut(
        id=grant.id,
        grantee_type=grant.grantee_type,
        grantee_id=grant.grantee_id,
        grantee_label=grantee_label,
        grantee_email=grantee_email,
        granted_by=grant.granted_by,
        granter_email=granter.email if granter else None,
        granter_name=granter.full_name if granter else None,
        granted_at=grant.granted_at,
    )


@router.get(
    "/task-history-grants",
    response_model=List[TaskHistoryGlobalGrantOut],
)
async def list_task_history_global_grants(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """All system-wide task-history grants. SUPER_ADMIN only."""
    _require_super_admin(current_user)
    rows = (
        await db.execute(
            select(TaskHistoryGlobalGrant)
            .order_by(TaskHistoryGlobalGrant.granted_at.desc())
        )
    ).scalars().all()
    return [await _serialize_global_grant(db, g) for g in rows]


@router.post(
    "/task-history-grants",
    response_model=TaskHistoryGlobalGrantOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_task_history_global_grant(
    body: TaskHistoryGlobalGrantCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Grant a user or role read access to every task's history. Idempotent
    on (grantee_type, grantee_id) — a duplicate request returns the existing
    row instead of erroring on the unique constraint."""
    _require_super_admin(current_user)

    grantee_id = body.grantee_id.strip()
    if body.grantee_type == GranteeType.USER:
        try:
            uid = UUID(grantee_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="grantee_id must be a user UUID")
        exists = await db.execute(select(User.id).where(User.id == uid))
        if exists.scalar_one_or_none() is None:
            raise HTTPException(status_code=400, detail="User not found")
    else:
        if grantee_id not in {r.value for r in Role}:
            raise HTTPException(status_code=400, detail="Invalid role value")

    existing = (
        await db.execute(
            select(TaskHistoryGlobalGrant).where(
                TaskHistoryGlobalGrant.grantee_type == body.grantee_type,
                TaskHistoryGlobalGrant.grantee_id == grantee_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return await _serialize_global_grant(db, existing)

    grant = TaskHistoryGlobalGrant(
        grantee_type=body.grantee_type,
        grantee_id=grantee_id,
        granted_by=current_user.id,
    )
    db.add(grant)
    db.add(
        AuditLog(
            entity_type="task_history_global_grant",
            entity_id=str(grant.id),
            action="history_global_grant_added",
            new_data={
                "grantee_type": body.grantee_type.value,
                "grantee_id": grantee_id,
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.commit()
    await db.refresh(grant)
    return await _serialize_global_grant(db, grant)


@router.delete(
    "/task-history-grants/{grant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_task_history_global_grant(
    grant_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Revoke a system-wide task-history grant."""
    _require_super_admin(current_user)

    grant = (
        await db.execute(
            select(TaskHistoryGlobalGrant).where(
                TaskHistoryGlobalGrant.id == grant_id,
            )
        )
    ).scalar_one_or_none()
    if grant is None:
        raise HTTPException(status_code=404, detail="Grant not found")

    db.add(
        AuditLog(
            entity_type="task_history_global_grant",
            entity_id=str(grant.id),
            action="history_global_grant_revoked",
            old_data={
                "grantee_type": grant.grantee_type.value,
                "grantee_id": grant.grantee_id,
            },
            user_id=current_user.id,
            user_email=current_user.email,
        )
    )
    await db.delete(grant)
    await db.commit()
