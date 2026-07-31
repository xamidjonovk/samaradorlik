import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.auth.deps import get_current_user
from app.domains.data_reports import service as report_svc
from app.domains.data_reports.analysis import analyse
from app.domains.data_reports.excel import ExcelParseError, parse_excel
from app.domains.data_reports.models import DataReport
from app.domains.data_reports.schemas import (
    DataReportOut,
    DataReportUpdate,
    DataReportVersionOut,
    DataReportVersionRef,
)
from app.domains.users.models import User
from app.shared.db.session import get_db
from app.shared.storage.minio_client import delete_object, get_object_stream, put_object

router = APIRouter(prefix="/data-reports", tags=["data-reports"])

#: Excel uploads are parsed fully in memory, so keep this well below the
#: task-attachment limit.
MAX_EXCEL_BYTES = 15 * 1024 * 1024

_XLSX_TYPES = {
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.ms-excel",
    "application/octet-stream",  # some browsers send this for .xlsx
}


async def _to_out(db: AsyncSession, report: DataReport, viewer: User) -> DataReportOut:
    latest = report_svc.latest_version(report)
    owner_name = await db.scalar(select(User.full_name).where(User.id == report.owner_id))
    return DataReportOut(
        id=report.id,
        title=report.title,
        prompt=report.prompt,
        owner_id=report.owner_id,
        owner_name=owner_name,
        department_id=report.department_id,
        created_at=report.created_at,
        updated_at=report.updated_at,
        version_count=len(report.versions),
        latest=DataReportVersionOut.model_validate(latest) if latest else None,
        history=[DataReportVersionRef.model_validate(v) for v in report.versions],
        can_edit=report_svc.can_edit(report, viewer),
    )


async def _read_excel(file: UploadFile) -> tuple[bytes, dict]:
    if file.content_type and file.content_type not in _XLSX_TYPES:
        raise HTTPException(status_code=400, detail="Faqat Excel (.xlsx) fayl yuklanadi")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Fayl bo'sh")
    if len(data) > MAX_EXCEL_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Fayl hajmi {MAX_EXCEL_BYTES // (1024 * 1024)} MB dan oshmasligi kerak",
        )
    try:
        parsed = parse_excel(data)
    except ExcelParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return data, parsed


@router.get("", response_model=list[DataReportOut])
async def list_data_reports(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Own reports + (for leaders) everything authored in the department subtree."""
    reports = await report_svc.visible_reports(db, current_user)
    return [await _to_out(db, r, current_user) for r in reports]


@router.post("", response_model=DataReportOut, status_code=status.HTTP_201_CREATED)
async def create_data_report(
    file: UploadFile = File(...),
    title: str = Form(...),
    prompt: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload an Excel sheet + prompt; the AI derives the charts."""
    title = title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Sarlavha kiritilishi shart")

    data, parsed = await _read_excel(file)
    analysis = await analyse(title, prompt, parsed)

    report = DataReport(
        title=title,
        prompt=(prompt or "").strip() or None,
        owner_id=current_user.id,
        department_id=current_user.department_id,
    )
    db.add(report)
    await db.flush()

    safe_name = (file.filename or "report.xlsx").replace("/", "_")[:255]
    key = f"data-reports/{report.id}/1/{safe_name}"
    put_object(key, data, file.content_type)

    db.add(report_svc.build_version(
        report_id=report.id,
        version_no=1,
        minio_key=key,
        filename=safe_name,
        size_bytes=len(data),
        parsed=parsed,
        analysis=analysis,
        uploaded_by=current_user.id,
    ))
    await db.commit()

    report = await report_svc.get_report(db, report.id)
    return await _to_out(db, report, current_user)


@router.post("/{report_id}/versions", response_model=DataReportOut, status_code=201)
async def upload_new_version(
    report_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Daily refresh: same report, new sheet, charts re-derived from the original prompt."""
    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not report_svc.can_edit(report, current_user):
        raise HTTPException(status_code=403, detail="Faqat hisobot muallifi yangilay oladi")

    data, parsed = await _read_excel(file)
    analysis = await analyse(report.title, report.prompt, parsed)

    version_no = await report_svc.next_version_no(db, report.id)
    safe_name = (file.filename or "report.xlsx").replace("/", "_")[:255]
    key = f"data-reports/{report.id}/{version_no}/{safe_name}"
    put_object(key, data, file.content_type)

    db.add(report_svc.build_version(
        report_id=report.id,
        version_no=version_no,
        minio_key=key,
        filename=safe_name,
        size_bytes=len(data),
        parsed=parsed,
        analysis=analysis,
        uploaded_by=current_user.id,
    ))
    # Bump the parent so the dashboard's "newest first" ordering reflects the
    # refresh. Set explicitly — onupdate does not fire when no column changed.
    report.updated_at = datetime.now(timezone.utc)
    await db.commit()

    report = await report_svc.get_report(db, report.id)
    return await _to_out(db, report, current_user)


@router.get("/{report_id}", response_model=DataReportOut)
async def get_data_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not await report_svc.can_view(db, report, current_user):
        raise HTTPException(status_code=403, detail="Bu hisobotni ko'rish huquqi yo'q")
    return await _to_out(db, report, current_user)


@router.get("/{report_id}/versions/{version_id}", response_model=DataReportVersionOut)
async def get_version(
    report_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not await report_svc.can_view(db, report, current_user):
        raise HTTPException(status_code=403, detail="Bu hisobotni ko'rish huquqi yo'q")
    version = next((v for v in report.versions if v.id == version_id), None)
    if version is None:
        raise HTTPException(status_code=404)
    return DataReportVersionOut.model_validate(version)


@router.get("/{report_id}/versions/{version_id}/file")
async def download_version_file(
    report_id: uuid.UUID,
    version_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from urllib.parse import quote

    from fastapi.responses import StreamingResponse

    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not await report_svc.can_view(db, report, current_user):
        raise HTTPException(status_code=403, detail="Bu hisobotni ko'rish huquqi yo'q")
    version = next((v for v in report.versions if v.id == version_id), None)
    if version is None:
        raise HTTPException(status_code=404)

    stream = get_object_stream(version.minio_key)

    def _iter_and_release():
        try:
            yield from stream.stream(32 * 1024)
        finally:
            stream.close()
            stream.release_conn()

    quoted = quote(version.filename, safe="")
    return StreamingResponse(
        _iter_and_release(),
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quoted}"},
    )


@router.patch("/{report_id}", response_model=DataReportOut)
async def update_data_report(
    report_id: uuid.UUID,
    body: DataReportUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not report_svc.can_edit(report, current_user):
        raise HTTPException(status_code=403, detail="Faqat hisobot muallifi tahrirlay oladi")

    if body.title is not None:
        report.title = body.title.strip()
    if body.prompt is not None:
        report.prompt = body.prompt.strip() or None
    await db.commit()

    report = await report_svc.get_report(db, report_id)
    return await _to_out(db, report, current_user)


@router.delete("/{report_id}", status_code=204)
async def delete_data_report(
    report_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    report = await report_svc.get_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404)
    if not report_svc.can_edit(report, current_user):
        raise HTTPException(status_code=403, detail="Faqat hisobot muallifi o'chira oladi")

    keys = [v.minio_key for v in report.versions]
    await db.delete(report)
    await db.commit()
    # Best-effort blob cleanup — a stale object is harmless, a failed request is not.
    for key in keys:
        try:
            delete_object(key)
        except Exception:  # noqa: BLE001
            pass
