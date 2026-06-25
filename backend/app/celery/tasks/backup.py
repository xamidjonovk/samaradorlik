"""TZ §11: pg_dump every 6h, stream gzip to MinIO, enforce retention."""
import gzip
import logging
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone

from celery import shared_task
from minio import Minio
from minio.commonconfig import CopySource

from app.shared.core.config import settings

logger = logging.getLogger(__name__)

DAILY_PREFIX = "daily/"
WEEKLY_PREFIX = "weekly/"


def _minio_client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _ensure_bucket(client: Minio) -> None:
    if not client.bucket_exists(settings.MINIO_BACKUP_BUCKET):
        client.make_bucket(settings.MINIO_BACKUP_BUCKET)


def _libpq_url() -> str:
    # Settings.DATABASE_URL uses asyncpg driver scheme; pg_dump wants libpq.
    return re.sub(r"^postgresql\+[^:]+", "postgresql", settings.DATABASE_URL)


def _prune(client: Minio, prefix: str, keep: int) -> int:
    objs = list(
        client.list_objects(settings.MINIO_BACKUP_BUCKET, prefix=prefix, recursive=True)
    )
    objs.sort(key=lambda o: o.last_modified or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    removed = 0
    for obj in objs[keep:]:
        client.remove_object(settings.MINIO_BACKUP_BUCKET, obj.object_name)
        removed += 1
    return removed


def _run_pg_dump(target_path: str) -> None:
    cmd = [
        "pg_dump",
        "--format=plain",
        "--no-owner",
        "--no-privileges",
        "--clean",
        "--if-exists",
        _libpq_url(),
    ]
    with gzip.open(target_path, "wb", compresslevel=6) as gz:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdout is not None
        try:
            while True:
                chunk = proc.stdout.read(1024 * 1024)
                if not chunk:
                    break
                gz.write(chunk)
        finally:
            proc.stdout.close()
        rc = proc.wait()
    if rc != 0:
        stderr = (proc.stderr.read() if proc.stderr else b"").decode(errors="replace")
        raise RuntimeError(f"pg_dump exit {rc}: {stderr.strip()}")


@shared_task(
    name="app.celery.tasks.backup.backup_database",
    bind=True,
    max_retries=2,
    soft_time_limit=1800,
    time_limit=3600,
)
def backup_database(self):
    client = _minio_client()
    _ensure_bucket(client)

    now = datetime.now(timezone.utc)
    ts = now.strftime("%Y%m%dT%H%M%SZ")
    object_name = f"{DAILY_PREFIX}db-{ts}.sql.gz"

    fd, tmp_path = tempfile.mkstemp(prefix="pgdump-", suffix=".sql.gz")
    os.close(fd)
    try:
        try:
            _run_pg_dump(tmp_path)
        except Exception as exc:
            logger.error("pg_dump failed: %s", exc)
            raise self.retry(exc=exc, countdown=300)

        size = os.path.getsize(tmp_path)
        client.fput_object(
            settings.MINIO_BACKUP_BUCKET,
            object_name,
            tmp_path,
            content_type="application/gzip",
        )
        logger.info("Backup uploaded: %s (%d bytes)", object_name, size)
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    weekly_copied = None
    # Weekly snapshot — Monday 00:00-05:59 UTC run (first of the ISO week).
    if now.weekday() == 0 and now.hour < 6:
        weekly_copied = f"{WEEKLY_PREFIX}db-{now.strftime('%GW%V')}-{ts}.sql.gz"
        try:
            client.copy_object(
                settings.MINIO_BACKUP_BUCKET,
                weekly_copied,
                CopySource(settings.MINIO_BACKUP_BUCKET, object_name),
            )
        except Exception as exc:
            logger.warning("Weekly snapshot copy failed: %s", exc)
            weekly_copied = None

    pruned_daily = _prune(client, DAILY_PREFIX, settings.BACKUP_RETENTION_DAILY)
    pruned_weekly = _prune(client, WEEKLY_PREFIX, settings.BACKUP_RETENTION_WEEKLY)

    return {
        "object": object_name,
        "bytes": size,
        "weekly": weekly_copied,
        "pruned_daily": pruned_daily,
        "pruned_weekly": pruned_weekly,
    }
