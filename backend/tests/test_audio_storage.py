"""Unit tests for audio chunk MinIO storage (projects-ednt).

Tests run without a real MinIO server — the minio.Minio client is mocked.
Covers:
- Object key generation convention
- store_chunk returns correct key and calls put_object with right args
- presigned_chunk_url delegates to presigned_get_object
- delete_chunk calls remove_object
- Bucket auto-creation on first store
"""
from __future__ import annotations

import io
import uuid
from datetime import timedelta
from unittest.mock import MagicMock, patch, call

import pytest

from app.domains.audio import storage as audio_storage


SESSION_ID = str(uuid.uuid4())
CHUNK_ID = str(uuid.uuid4())
SEQUENCE = 3
BUCKET = "audio-chunks"
DATA = b"\x00\x01\x02\x03" * 64  # 256 bytes of dummy Opus data


@pytest.fixture(autouse=True)
def clear_lru_cache():
    """Ensure a fresh Minio client mock for every test."""
    audio_storage._audio_client.cache_clear()
    yield
    audio_storage._audio_client.cache_clear()


@pytest.fixture
def mock_minio(monkeypatch):
    """Patch Minio constructor to return a controllable MagicMock."""
    client = MagicMock()
    client.bucket_exists.return_value = True  # bucket already exists by default
    monkeypatch.setattr(audio_storage, "Minio", lambda *a, **kw: client)
    return client


# ---------------------------------------------------------------------------
# Key format
# ---------------------------------------------------------------------------

def test_make_key_format():
    key = audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    assert key.startswith(f"sessions/{SESSION_ID}/chunks/")
    # sequence zero-padded to 6 digits
    assert f"/{SEQUENCE:06d}-{CHUNK_ID}.opus" in key


def test_make_key_ordering():
    """Lower sequence → lexicographically smaller key within same session."""
    key_1 = audio_storage._make_key(SESSION_ID, CHUNK_ID, 1)
    key_2 = audio_storage._make_key(SESSION_ID, CHUNK_ID, 2)
    assert key_1 < key_2


# ---------------------------------------------------------------------------
# store_chunk
# ---------------------------------------------------------------------------

def test_store_chunk_returns_minio_key(mock_minio):
    key = audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)
    expected = audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    assert key == expected


def test_store_chunk_calls_put_object(mock_minio):
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)

    mock_minio.put_object.assert_called_once()
    args, kwargs = mock_minio.put_object.call_args
    bucket, key, body, *_ = args

    assert bucket == BUCKET
    assert key == audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    assert isinstance(body, io.BytesIO)
    assert body.read() == DATA


def test_store_chunk_passes_correct_size(mock_minio):
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)
    _, kwargs = mock_minio.put_object.call_args
    # length is a keyword argument
    assert kwargs.get("length") == len(DATA)


def test_store_chunk_default_content_type(mock_minio):
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)
    _, kwargs = mock_minio.put_object.call_args
    assert kwargs.get("content_type") == "audio/ogg; codecs=opus"


def test_store_chunk_custom_content_type(mock_minio):
    ct = "audio/webm; codecs=opus"
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA, content_type=ct)
    _, kwargs = mock_minio.put_object.call_args
    assert kwargs.get("content_type") == ct


# ---------------------------------------------------------------------------
# Bucket auto-creation
# ---------------------------------------------------------------------------

def test_store_chunk_creates_bucket_if_missing(mock_minio):
    mock_minio.bucket_exists.return_value = False
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)
    mock_minio.make_bucket.assert_called_once_with(BUCKET)


def test_store_chunk_skips_make_bucket_if_exists(mock_minio):
    mock_minio.bucket_exists.return_value = True
    audio_storage.store_chunk(SESSION_ID, CHUNK_ID, SEQUENCE, DATA)
    mock_minio.make_bucket.assert_not_called()


# ---------------------------------------------------------------------------
# presigned_chunk_url
# ---------------------------------------------------------------------------

def test_presigned_url_delegates_to_minio(mock_minio):
    key = audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    mock_minio.presigned_get_object.return_value = "https://minio/signed"

    url = audio_storage.presigned_chunk_url(key)

    assert url == "https://minio/signed"
    mock_minio.presigned_get_object.assert_called_once_with(
        BUCKET, key, expires=timedelta(seconds=3600)
    )


def test_presigned_url_custom_expiry(mock_minio):
    key = audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    mock_minio.presigned_get_object.return_value = "https://minio/signed"

    audio_storage.presigned_chunk_url(key, expires_seconds=300)

    _, kwargs = mock_minio.presigned_get_object.call_args
    assert kwargs["expires"] == timedelta(seconds=300)


# ---------------------------------------------------------------------------
# delete_chunk
# ---------------------------------------------------------------------------

def test_delete_chunk_calls_remove_object(mock_minio):
    key = audio_storage._make_key(SESSION_ID, CHUNK_ID, SEQUENCE)
    audio_storage.delete_chunk(key)
    mock_minio.remove_object.assert_called_once_with(BUCKET, key)
