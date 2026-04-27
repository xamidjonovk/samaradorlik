"""TZ §9 — KPI HR export endpoint.

GET /reports/kpi/export?from=&to=&format=xlsx|json&department_id=
"""
from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.shared.core.rbac import Permission, has_permission
from app.domains.reports.kpi import build_kpi_report, report_to_xlsx_bytes
from app.domains.users.models import User
from app.shared.db.session import get_db

router = APIRouter(prefix="/reports", tags=["reports"])


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _require_export(user: User) -> None:
    if not has_permission(user.role, Permission.REPORT_EXPORT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")


@router.get("/kpi/export")
async def export_kpi(
    from_: datetime = Query(..., alias="from"),
    to: datetime = Query(...),
    format: Literal["xlsx", "json"] = Query("xlsx"),
    department_id: Optional[UUID] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_export(current_user)
    if to <= from_:
        raise HTTPException(status_code=400, detail="`to` must be after `from`")

    report = await build_kpi_report(db, from_dt=from_, to_dt=to, department_id=department_id)

    if format == "json":
        return {
            "from": report.from_dt.isoformat(),
            "to": report.to_dt.isoformat(),
            "current": [r.as_dict() for r in report.current],
            "yoy": [r.as_dict() for r in report.yoy],
        }

    payload = report_to_xlsx_bytes(report)
    filename = f"kpi_{report.from_dt.date()}_{report.to_dt.date()}.xlsx"
    return Response(
        content=payload,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
