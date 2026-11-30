"""TZ §4 — audit log export rendering (PDF + xlsx).

Service layer is pure/sync: takes already-fetched rows + metadata and returns bytes.
Celery task handles IO (DB fetch, MinIO upload, notification).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.audit.models import AuditLog


XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PDF_MIME = "application/pdf"

# Cap rows to keep export generation bounded. Report requesters who hit the cap
# get a truncation note at the top of the file.
MAX_ROWS = 10_000


@dataclass
class AuditExportFilters:
    entity_type: Optional[str] = None
    entity_id: Optional[str] = None
    task_id: Optional[str] = None    # sugar: entity_type="task", entity_id=task_id
    user_id: Optional[str] = None
    action: Optional[str] = None
    from_dt: Optional[datetime] = None
    to_dt: Optional[datetime] = None

    def normalized(self) -> "AuditExportFilters":
        if self.task_id and not self.entity_type:
            return AuditExportFilters(
                entity_type="task",
                entity_id=self.task_id,
                user_id=self.user_id,
                action=self.action,
                from_dt=self.from_dt,
                to_dt=self.to_dt,
            )
        return self

    def as_dict(self) -> dict:
        return {
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "task_id": self.task_id,
            "user_id": self.user_id,
            "action": self.action,
            "from_dt": self.from_dt.isoformat() if self.from_dt else None,
            "to_dt": self.to_dt.isoformat() if self.to_dt else None,
        }


async def fetch_audit_logs(
    db: AsyncSession, filters: AuditExportFilters, limit: int = MAX_ROWS
) -> list[AuditLog]:
    f = filters.normalized()
    conds = []
    if f.entity_type:
        conds.append(AuditLog.entity_type == f.entity_type)
    if f.entity_id:
        conds.append(AuditLog.entity_id == str(f.entity_id))
    if f.user_id:
        conds.append(AuditLog.user_id == f.user_id)
    if f.action:
        conds.append(AuditLog.action == f.action)
    if f.from_dt:
        conds.append(AuditLog.created_at >= f.from_dt)
    if f.to_dt:
        conds.append(AuditLog.created_at < f.to_dt)

    q = select(AuditLog)
    if conds:
        q = q.where(and_(*conds))
    q = q.order_by(AuditLog.created_at.asc()).limit(limit)
    result = await db.execute(q)
    return list(result.scalars().all())


_HEADERS = [
    "Timestamp (UTC)",
    "Entity type",
    "Entity ID",
    "Action",
    "User",
    "IP",
    "Old data",
    "New data",
]


def _json_cell(data: Optional[dict]) -> str:
    if data is None:
        return ""
    try:
        return json.dumps(data, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        return str(data)


def _truncate_cell(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: limit - 1] + "…"


def logs_to_xlsx_bytes(
    logs: list[AuditLog],
    filters: AuditExportFilters,
    truncated: bool = False,
) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Audit"

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="305496")
    center = Alignment(horizontal="center")

    f = filters.normalized()
    meta = [
        ["Generated", datetime.utcnow().isoformat(timespec="seconds") + "Z"],
        ["Entity type", f.entity_type or "(any)"],
        ["Entity ID", f.entity_id or "(any)"],
        ["User", f.user_id or "(any)"],
        ["Action", f.action or "(any)"],
        ["From", f.from_dt.isoformat() if f.from_dt else "(open)"],
        ["To", f.to_dt.isoformat() if f.to_dt else "(open)"],
        ["Rows", len(logs)],
    ]
    if truncated:
        meta.append(["Note", f"Truncated to first {MAX_ROWS} rows — narrow filters"])
    for row in meta:
        ws.append(row)
    ws.append([])

    ws.append(_HEADERS)
    header_row = ws.max_row
    for col_idx in range(1, len(_HEADERS) + 1):
        cell = ws.cell(row=header_row, column=col_idx)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = center

    for log in logs:
        ws.append(
            [
                log.created_at.replace(tzinfo=None).isoformat(timespec="seconds")
                if log.created_at
                else "",
                log.entity_type,
                log.entity_id,
                log.action,
                log.user_email or (str(log.user_id) if log.user_id else ""),
                log.ip_address or "",
                _truncate_cell(_json_cell(log.old_data), 32_000),
                _truncate_cell(_json_cell(log.new_data), 32_000),
            ]
        )

    widths = [22, 16, 38, 22, 32, 18, 60, 60]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def logs_to_pdf_bytes(
    logs: list[AuditLog],
    filters: AuditExportFilters,
    truncated: bool = False,
) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title="Audit log export",
    )
    styles = getSampleStyleSheet()
    small = ParagraphStyle(
        "small", parent=styles["BodyText"], fontSize=7, leading=9, wordWrap="CJK"
    )
    h1 = styles["Heading2"]

    f = filters.normalized()
    story = [
        Paragraph("Audit log export", h1),
        Paragraph(
            f"Generated {datetime.utcnow().isoformat(timespec='seconds')}Z &middot; "
            f"rows={len(logs)}"
            + (f" &middot; <b>truncated</b> at {MAX_ROWS}" if truncated else ""),
            styles["BodyText"],
        ),
        Paragraph(
            f"Filters: entity_type={f.entity_type or '(any)'}, "
            f"entity_id={f.entity_id or '(any)'}, user={f.user_id or '(any)'}, "
            f"action={f.action or '(any)'}, "
            f"from={f.from_dt.isoformat() if f.from_dt else '(open)'}, "
            f"to={f.to_dt.isoformat() if f.to_dt else '(open)'}",
            styles["BodyText"],
        ),
        Spacer(1, 6),
    ]

    def p(text: str) -> Paragraph:
        # Escape to avoid ReportLab treating JSON angle brackets as markup.
        safe = (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        return Paragraph(safe, small)

    rows = [[p(h) for h in _HEADERS]]
    for log in logs:
        rows.append(
            [
                p(
                    log.created_at.replace(tzinfo=None).isoformat(timespec="seconds")
                    if log.created_at
                    else ""
                ),
                p(log.entity_type or ""),
                p(log.entity_id or ""),
                p(log.action or ""),
                p(log.user_email or (str(log.user_id) if log.user_id else "")),
                p(log.ip_address or ""),
                p(_truncate_cell(_json_cell(log.old_data), 1_000)),
                p(_truncate_cell(_json_cell(log.new_data), 1_000)),
            ]
        )

    col_widths = [26 * mm, 18 * mm, 34 * mm, 26 * mm, 34 * mm, 22 * mm, 55 * mm, 55 * mm]
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#305496")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                (
                    "ROWBACKGROUNDS",
                    (0, 1),
                    (-1, -1),
                    [colors.whitesmoke, colors.white],
                ),
            ]
        )
    )
    story.append(table)
    doc.build(story)
    return buf.getvalue()
