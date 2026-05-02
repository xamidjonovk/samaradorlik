"""Shared MinIO client + helpers for primary file bucket (settings.MINIO_BUCKET).

Backups use a separate code path in app/celery/tasks/backup.py with its own
client and the dedicated MINIO_BACKUP_BUCKET — keep concerns split.
"""
from __future__ import annotations

import io
from datetime import timedelta
from functools import lru_cache

from minio import Minio

from app.shared.core.config import settings


MAX_UPLOAD_BYTES = 25 * 1024 * 1024


@lru_cache(maxsize=1)
def minio_client() -> Minio:
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _ensure_bucket(client: Minio) -> None:
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)


def put_object(
    key: str,
    data: bytes,
    content_type: str | None,
) -> None:
    client = minio_client()
    _ensure_bucket(client)
    client.put_object(
        settings.MINIO_BUCKET,
        key,
        io.BytesIO(data),
        length=len(data),
        content_type=content_type or "application/octet-stream",
    )


def presigned_get_url(key: str, expires_seconds: int = 3600) -> str:
    return minio_client().presigned_get_object(
        settings.MINIO_BUCKET,
        key,
        expires=timedelta(seconds=expires_seconds),
    )


def get_object_stream(key: str):
    """Open a streaming read against MinIO. Caller MUST close the returned
    response (urllib3.HTTPResponse) after consuming or releasing the body —
    use it inside a generator that closes in `finally`. Raises if the object
    is missing.
    """
    return minio_client().get_object(settings.MINIO_BUCKET, key)


def stat_object(key: str):
    """Server-side stat — used to set Content-Length on streamed responses
    when the row's cached size_bytes is missing or stale.
    """
    return minio_client().stat_object(settings.MINIO_BUCKET, key)


def delete_object(key: str) -> None:
    minio_client().remove_object(settings.MINIO_BUCKET, key)
