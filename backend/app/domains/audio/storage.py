"""MinIO storage operations for the audio pipeline.

Keeps audio chunks in a dedicated bucket (MINIO_AUDIO_BUCKET) separate
from the primary file bucket so retention / lifecycle rules stay independent.

Public API
----------
store_chunk(session_id, chunk_id, sequence, data, content_type)
    -> minio_key  (str)

presigned_chunk_url(minio_key, expires_seconds)
    -> url  (str)

delete_chunk(minio_key)
    -> None
"""
from __future__ import annotations

import io
import logging
from datetime import timedelta
from functools import lru_cache

from minio import Minio

from app.shared.core.config import settings

logger = logging.getLogger(__name__)

# Dedicated bucket name for raw audio chunks.
# Configurable via MINIO_AUDIO_BUCKET env var so ops can set a separate
# lifecycle policy independently from the primary file bucket.
AUDIO_BUCKET: str = settings.MINIO_AUDIO_BUCKET


@lru_cache(maxsize=1)
def _audio_client() -> Minio:
    """Return a cached MinIO client using the same connection settings as the
    primary file bucket client.  We keep a separate lru_cache instance so we
    can call _ensure_audio_bucket() once at startup without touching the
    primary bucket's singleton.
    """
    return Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )


def _ensure_audio_bucket(client: Minio) -> None:
    if not client.bucket_exists(AUDIO_BUCKET):
        client.make_bucket(AUDIO_BUCKET)
        logger.info("Created MinIO bucket: %s", AUDIO_BUCKET)


def _make_key(session_id: str, chunk_id: str, sequence: int) -> str:
    """Object key layout: sessions/<session_id>/chunks/<seq>-<chunk_id>.opus

    The sequence prefix keeps chunks lexicographically ordered within a
    session prefix, which simplifies listing and debugging.
    """
    return f"sessions/{session_id}/chunks/{sequence:06d}-{chunk_id}.opus"


def store_chunk(
    session_id: str,
    chunk_id: str,
    sequence: int,
    data: bytes,
    content_type: str = "audio/ogg; codecs=opus",
) -> str:
    """Upload raw audio bytes to MinIO and return the object key.

    Raises on MinIO error — caller is responsible for retry / status update.
    """
    client = _audio_client()
    _ensure_audio_bucket(client)
    key = _make_key(session_id, chunk_id, sequence)
    client.put_object(
        AUDIO_BUCKET,
        key,
        io.BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    logger.debug("Stored audio chunk key=%s size=%d", key, len(data))
    return key


def presigned_chunk_url(minio_key: str, expires_seconds: int = 3600) -> str:
    """Generate a presigned GET URL so STT workers can fetch the chunk
    directly without going through the API server.
    """
    return _audio_client().presigned_get_object(
        AUDIO_BUCKET,
        minio_key,
        expires=timedelta(seconds=expires_seconds),
    )


def delete_chunk(minio_key: str) -> None:
    """Remove a chunk object — used during session cleanup / GDPR delete."""
    _audio_client().remove_object(AUDIO_BUCKET, minio_key)
    logger.debug("Deleted audio chunk key=%s", minio_key)


def list_session_chunk_keys(session_id: str) -> list[str]:
    """Return all chunk object keys for a session, sorted lexicographically
    (which matches upload order because keys use zero-padded sequence numbers).
    """
    client = _audio_client()
    objects = client.list_objects(AUDIO_BUCKET, prefix=f"sessions/{session_id}/chunks/", recursive=True)
    keys = sorted(obj.object_name for obj in objects)
    logger.debug("Listed %d chunk keys for session=%s", len(keys), session_id)
    return keys


def stream_session_chunks(session_id: str):
    """Generator that yields raw bytes for each chunk in order.

    Caller concatenates them to get the full session audio stream.
    MinIO get_object returns a response that must be closed — this generator
    handles cleanup via try/finally on each chunk.
    """
    client = _audio_client()
    keys = list_session_chunk_keys(session_id)
    for key in keys:
        response = client.get_object(AUDIO_BUCKET, key)
        try:
            yield response.read()
        finally:
            response.close()
            response.release_conn()


def download_session_chunks(session_id: str, dst_dir):
    """Download every chunk for a session into dst_dir in upload order.

    Returns a list of local Path objects, sorted by the original sequence
    (lex order on the zero-padded key matches sequence order).
    """
    import pathlib

    dst = pathlib.Path(dst_dir)
    dst.mkdir(parents=True, exist_ok=True)

    client = _audio_client()
    keys = list_session_chunk_keys(session_id)
    paths: list[pathlib.Path] = []
    for idx, key in enumerate(keys):
        local = dst / f"part_{idx:06d}.webm"
        response = client.get_object(AUDIO_BUCKET, key)
        try:
            with open(local, "wb") as fh:
                for data in response.stream(amt=1024 * 1024):
                    fh.write(data)
        finally:
            response.close()
            response.release_conn()
        paths.append(local)
    return paths
