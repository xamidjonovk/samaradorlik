"""TZ §4 — async audit log export (PDF/xlsx) → MinIO → notification."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta
from io import BytesIO
from typing import Optional

from celery import shared_task
from minio import Minio

from app.shared.core.config import settings
from app.shared.celery.asyncio_runner import run_async
from app.domains.reports.audit_export import (
    AuditExportFilters,
    MAX_ROWS,
    PDF_MIME,
    XLSX_MIME,
    fetch_audit_logs,
    logs_to_pdf_bytes,
    logs_to_xlsx_bytes,
)

logger = logging.getLogger(__name__)

EXPORT_PREFIX = "audit-exports/"
# Presigned URL valid for 24h — user receives link via notification.
DOWNLOAD_TTL = timedelta(hours=24)


def _minio_client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _ensure_bucket(client: Minio) -> None:
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value)


# Shared runner: disposes the connection pool before the loop closes, so a
# pooled asyncpg connection is never reused from a different event loop.
_run_async = run_async


@shared_task(
    name="app.celery.tasks.audit_export.export_audit_log",
    bind=True,
    max_retries=2,
    soft_time_limit=600,
    time_limit=900,
)
def export_audit_log(
    self,
    *,
    job_id: str,
    requester_id: str,
    fmt: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[str] = None,
    task_id: Optional[str] = None,
    user_id: Optional[str] = None,
    action: Optional[str] = None,
    from_dt: Optional[str] = None,
    to_dt: Optional[str] = None,
) -> dict:
    fmt = fmt.lower()
    if fmt not in ("pdf", "xlsx"):
        raise ValueError(f"unsupported format: {fmt}")

    filters = AuditExportFilters(
        entity_type=entity_type,
        entity_id=entity_id,
        task_id=task_id,
        user_id=user_id,
        action=action,
        from_dt=_parse_dt(from_dt),
        to_dt=_parse_dt(to_dt),
    )

    try:
        logs = _run_async(_fetch(filters))
    except Exception as exc:
        logger.error("audit export fetch failed: %s", exc)
        raise self.retry(exc=exc, countdown=60)

    truncated = len(logs) >= MAX_ROWS

    if fmt == "xlsx":
        payload = logs_to_xlsx_bytes(logs, filters, truncated=truncated)
        content_type = XLSX_MIME
        ext = "xlsx"
    else:
        payload = logs_to_pdf_bytes(logs, filters, truncated=truncated)
        content_type = PDF_MIME
        ext = "pdf"

    object_name = f"{EXPORT_PREFIX}{job_id}.{ext}"
    client = _minio_client()
    _ensure_bucket(client)
    client.put_object(
        settings.MINIO_BUCKET,
        object_name,
        BytesIO(payload),
        length=len(payload),
        content_type=content_type,
    )

    # Presigned GET — users fetch the file directly from MinIO.
    download_url = client.presigned_get_object(
        settings.MINIO_BUCKET, object_name, expires=DOWNLOAD_TTL
    )

    result = {
        "job_id": job_id,
        "object": object_name,
        "bytes": len(payload),
        "rows": len(logs),
        "truncated": truncated,
        "format": fmt,
        "download_url": download_url,
        "expires_at": (datetime.utcnow() + DOWNLOAD_TTL).isoformat() + "Z",
    }

    try:
        _run_async(_notify(requester_id, result, filters))
    except Exception as exc:
        # Never lose the file because notification failed.
        logger.error("audit export notify failed (file kept): %s", exc)

    return result


async def _fetch(filters: AuditExportFilters):
    from app.shared.db.session import AsyncSessionLocal

    async with AsyncSessionLocal() as db:
        return await fetch_audit_logs(db, filters)


async def _notify(requester_id: str, result: dict, filters: AuditExportFilters) -> None:
    from sqlalchemy.dialects.postgresql import UUID  # noqa: F401  (ensure registered)

    from app.shared.db.session import AsyncSessionLocal
    from app.shared.kafka.producer import publish_notification
    from app.domains.notifications.models import (
        Notification,
        NotificationChannel,
        NotificationType,
    )

    title = "Audit export tayyor"
    body = (
        f"{result['rows']} qator · {result['format'].upper()} · "
        f"{result['bytes'] // 1024} KB"
    )
    if result["truncated"]:
        body += " · truncated"

    data = {
        "job_id": result["job_id"],
        "format": result["format"],
        "rows": result["rows"],
        "bytes": result["bytes"],
        "truncated": result["truncated"],
        "download_url": result["download_url"],
        "expires_at": result["expires_at"],
        "filters": filters.normalized().as_dict(),
    }

    notif_id = uuid.uuid4()
    async with AsyncSessionLocal() as db:
        db.add(
            Notification(
                id=notif_id,
                user_id=uuid.UUID(requester_id),
                type=NotificationType.REPORT_READY,
                title=title,
                body=body,
                data=data,
                channel=NotificationChannel.IN_APP,
            )
        )
        await db.commit()

    await publish_notification(
        user_id=requester_id,
        notif_type=NotificationType.REPORT_READY.value,
        title=title,
        body=body,
        data=data,
        channels=["push", "email"],
    )

    from app.domains.notifications.service import enqueue_push
    enqueue_push(
        user_id=requester_id,
        event_type="report.ready",
        title=title,
        body=body,
        data={**data, "id": str(notif_id)},
    )
