"""Data reports — business rules.

Visibility ("xodim va undan tepadagi rahbarlar"): a report is scoped to the
department it was created in. A viewer sees it when the report's department
sits in the viewer's own department subtree — i.e. the viewer is at or above
the author in the org tree — and the viewer holds a leadership role. Authors
always see their own reports, and SUPER_ADMIN sees everything.

Expressed as a subtree lookup rather than an ancestor walk because that is one
recursive CTE per request instead of one per report.
"""
from __future__ import annotations

import uuid
from typing import Any, Sequence

from sqlalchemy import literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domains.data_reports.models import DataReport, DataReportVersion
from app.domains.departments.models import Department
from app.shared.core.rbac import Role

#: Roles allowed to see reports authored by someone else in their subtree.
LEADER_ROLES = (Role.BOLIM_BOSHLIGHI, Role.RAHBAR, Role.SUPER_ADMIN)


class ReportError(Exception):
    """Rule violation — message is surfaced to the caller."""


async def descendant_dept_ids(db: AsyncSession, root_id: uuid.UUID) -> set[uuid.UUID]:
    """`root_id` plus every department beneath it (recursive CTE, no depth cap)."""
    anchor = (
        select(Department.id.label("id"))
        .where(Department.id == root_id)
        .cte("dept_tree", recursive=True)
    )
    child = Department.__table__.alias("child")
    # UNION (not UNION ALL): dedupes, so a corrupt parent_id cycle terminates
    # instead of spinning the recursive CTE forever.
    tree = anchor.union(
        select(child.c.id).where(child.c.parent_id == anchor.c.id)
    )
    rows = await db.execute(select(tree.c.id))
    return {r[0] for r in rows.all()}


def _is_leader(user) -> bool:
    return user.role in LEADER_ROLES


async def visible_reports(db: AsyncSession, viewer) -> list[DataReport]:
    """Reports the viewer may read, newest first, with versions eager-loaded."""
    query = select(DataReport).options(selectinload(DataReport.versions))

    if viewer.role != Role.SUPER_ADMIN:
        conditions = [DataReport.owner_id == viewer.id]
        if _is_leader(viewer) and viewer.department_id is not None:
            dept_ids = await descendant_dept_ids(db, viewer.department_id)
            if dept_ids:
                conditions.append(DataReport.department_id.in_(dept_ids))
        query = query.where(_or(conditions))

    query = query.order_by(DataReport.updated_at.desc())
    result = await db.execute(query)
    return list(result.scalars().all())


def _or(conditions: Sequence):
    from sqlalchemy import or_

    return or_(*conditions) if len(conditions) > 1 else conditions[0]


async def can_view(db: AsyncSession, report: DataReport, viewer) -> bool:
    if viewer.role == Role.SUPER_ADMIN or report.owner_id == viewer.id:
        return True
    if not _is_leader(viewer) or viewer.department_id is None:
        return False
    if report.department_id is None:
        return False
    return report.department_id in await descendant_dept_ids(db, viewer.department_id)


def can_edit(report: DataReport, viewer) -> bool:
    """Only the author (or a super admin) may add versions or delete."""
    return viewer.role == Role.SUPER_ADMIN or report.owner_id == viewer.id


async def get_report(db: AsyncSession, report_id: uuid.UUID) -> DataReport | None:
    """populate_existing: after adding a version the instance is already in the
    identity map with a stale `versions` collection (expire_on_commit=False),
    and a plain selectinload will not overwrite it."""
    result = await db.execute(
        select(DataReport)
        .options(selectinload(DataReport.versions))
        .where(DataReport.id == report_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one_or_none()


async def next_version_no(db: AsyncSession, report_id: uuid.UUID) -> int:
    from sqlalchemy import func

    current = await db.scalar(
        select(func.max(DataReportVersion.version_no)).where(
            DataReportVersion.report_id == report_id
        )
    )
    return (current or 0) + 1


def latest_version(report: DataReport) -> DataReportVersion | None:
    """Relationship is ordered version_no DESC, so the head is the newest."""
    return report.versions[0] if report.versions else None


def build_version(
    *,
    report_id: uuid.UUID,
    version_no: int,
    minio_key: str,
    filename: str,
    size_bytes: int,
    parsed: dict[str, Any],
    analysis: dict[str, Any],
    uploaded_by: uuid.UUID,
) -> DataReportVersion:
    return DataReportVersion(
        report_id=report_id,
        version_no=version_no,
        minio_key=minio_key,
        filename=filename,
        size_bytes=size_bytes,
        sheet_name=parsed["sheet_name"],
        columns=parsed["columns"],
        row_count=parsed["row_count"],
        charts=analysis["charts"],
        insights=analysis["insights"],
        summary=analysis["summary"],
        ai_error=analysis["ai_error"],
        uploaded_by=uploaded_by,
    )
