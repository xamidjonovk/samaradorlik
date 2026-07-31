import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.db.session import get_db
from app.shared.core.rbac import Permission
from app.shared.audit import publisher as audit_publisher
from app.shared.audit.events import AuditEvent
from app.domains.auth.deps import get_current_user, require_permission
from app.domains.users.models import User
from app.domains.staff.schemas import (
    ActivityDay,
    ActivitySeries,
    ManagerAssignRequest,
    StaffSummaryResponse,
    StaffTreeResponse,
)
from app.domains.staff.service import (
    ManagerAssignmentError,
    activity_series,
    assign_manager,
    build_hierarchy,
    build_summary,
    resolve_scope,
    _department_children_map,
    _subtree_from_children,
)

router = APIRouter(prefix="/staff", tags=["staff"])

ALLOWED_RANGES = (30, 90, 365)

# Must match the tz activity_series() buckets local_day in (service.py), so the
# window bound and the data bound agree regardless of container TZ.
_TASHKENT = ZoneInfo("Asia/Tashkent")


def _window(days: int) -> tuple[date, date]:
    today = datetime.now(_TASHKENT).date()
    return today - timedelta(days=days - 1), today


def _to_series(points, *, user_id=None, dept_id=None, lo: date, hi: date) -> ActivitySeries:
    """Fold DayPoint rows into one dense-per-present-day series."""
    by_day: dict[date, ActivityDay] = {}
    for p in points:
        entry = by_day.get(p.day)
        if entry is None:
            entry = ActivityDay(day=p.day, score=0, count=0, breakdown={})
            by_day[p.day] = entry
        entry.score += p.score
        entry.count += p.count
        entry.breakdown[p.category] = entry.breakdown.get(p.category, 0) + p.score
    days = [by_day[d] for d in sorted(by_day)]
    return ActivitySeries(
        user_id=user_id, dept_id=dept_id, date_from=lo, date_to=hi,
        days=days, total_score=sum(d.score for d in days),
    )


@router.get("/tree", response_model=StaffTreeResponse)
async def get_staff_tree(
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    return await build_hierarchy(db, current_user)


@router.get("/activity", response_model=list[ActivitySeries])
async def get_activity(
    user_ids: list[uuid.UUID] = Query(...),
    range: int = Query(90),
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    if range not in ALLOWED_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"range must be one of {ALLOWED_RANGES}",
        )

    scope = await resolve_scope(db, current_user)
    if scope is not None and not set(user_ids).issubset(scope):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="user outside your scope")

    lo, hi = _window(range)
    points = await activity_series(db, list(user_ids), lo, hi)
    grouped: dict[uuid.UUID, list] = {uid: [] for uid in user_ids}
    for p in points:
        grouped.setdefault(p.user_id, []).append(p)
    return [_to_series(pts, user_id=uid, lo=lo, hi=hi) for uid, pts in grouped.items()]


@router.get("/activity/rollup", response_model=ActivitySeries)
async def get_activity_rollup(
    dept_id: uuid.UUID = Query(...),
    range: int = Query(90),
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Subtree-aggregated series, so a collapsed block costs one request."""
    if range not in ALLOWED_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"range must be one of {ALLOWED_RANGES}",
        )

    scope = await resolve_scope(db, current_user)
    children = await _department_children_map(db)
    dept_ids = _subtree_from_children(children, dept_id)

    member_ids = set(
        (
            await db.execute(
                select(User.id).where(
                    User.department_id.in_(dept_ids),
                    User.is_active.is_(True),
                    User.deleted_at.is_(None),
                )
            )
        ).scalars().all()
    )
    if scope is not None:
        member_ids &= scope
    if not member_ids:
        lo, hi = _window(range)
        return _to_series([], dept_id=dept_id, lo=lo, hi=hi)

    lo, hi = _window(range)
    points = await activity_series(db, list(member_ids), lo, hi)
    return _to_series(points, dept_id=dept_id, lo=lo, hi=hi)


@router.get("/summary", response_model=StaffSummaryResponse)
async def get_summary(
    range: int = Query(30),
    limit: int = Query(5, ge=1, le=20),
    current_user: User = Depends(require_permission(Permission.STAFF_VIEW)),
    db: AsyncSession = Depends(get_db),
):
    """Headline staff numbers + top/low user and department rankings.

    Backs the dashboard widget; scope-bounded exactly like the other routes.
    """
    if range not in ALLOWED_RANGES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"range must be one of {ALLOWED_RANGES}",
        )

    lo, hi = _window(range)
    return await build_summary(db, current_user, lo, hi, limit=limit)


@router.patch("/users/{user_id}/manager", response_model=dict)
async def set_manager(
    user_id: uuid.UUID,
    body: ManagerAssignRequest,
    request: Request,
    current_user: User = Depends(require_permission(Permission.ADMIN_USERS)),
    db: AsyncSession = Depends(get_db),
):
    """Set or clear a user's reporting line. Requires admin:users, not staff:view."""
    try:
        user = await assign_manager(db, user_id, body.manager_id)
    except ManagerAssignmentError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    await audit_publisher.publish(
        db,
        AuditEvent(
            entity_type="user",
            entity_id=str(user_id),
            action="manager_assigned",
            user_id=current_user.id,
            user_email=current_user.email,
            ip_address=request.client.host if request.client else None,
            new_data={"manager_id": str(body.manager_id) if body.manager_id else None},
        ),
    )
    await db.commit()
    return {"id": str(user.id), "manager_id": str(user.manager_id) if user.manager_id else None}
