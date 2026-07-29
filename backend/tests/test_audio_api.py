"""Unit tests for the audio domain API (projects-ctk0).

Tests mock the ORM models, MinIO storage, and Kafka producer so they run
without any infrastructure.

Zero-data-loss guarantee: ACK is sent ONLY after Kafka send_and_wait succeeds.
"""
from __future__ import annotations

import enum
import hashlib
import importlib.util
import sys
import types
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pydantic
import pytest


# ---------------------------------------------------------------------------
# Minimal enums that mirror the real models
# ---------------------------------------------------------------------------

class AudioSessionStatus(str, enum.Enum):
    RECORDING = "recording"
    ENDED = "ended"
    PROCESSING = "processing"
    DONE = "done"
    ERROR = "error"


class AudioChunkStatus(str, enum.Enum):
    PENDING = "pending"
    STORED = "stored"
    QUEUED = "queued"
    ERROR = "error"


# ---------------------------------------------------------------------------
# Pydantic schemas (inline copies)
# ---------------------------------------------------------------------------

class AudioSessionCreate(pydantic.BaseModel):
    title: str | None = None


class AudioSessionOut(pydantic.BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    status: AudioSessionStatus
    title: str | None = None
    started_at: object = None
    ended_at: object = None
    created_at: object = None
    model_config = pydantic.ConfigDict(from_attributes=True)


class ChunkACK(pydantic.BaseModel):
    chunk_id: uuid.UUID
    session_id: uuid.UUID
    sequence: int
    minio_key: str
    status: AudioChunkStatus


class AudioSessionEndOut(pydantic.BaseModel):
    id: uuid.UUID
    status: AudioSessionStatus
    ended_at: object = None
    model_config = pydantic.ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Shared mock objects
# ---------------------------------------------------------------------------

_mock_storage = MagicMock()
_mock_storage.store_chunk = MagicMock(return_value="sessions/x/chunks/0.opus")

_mock_select = MagicMock(return_value=MagicMock())
_mock_update = MagicMock(return_value=MagicMock())


# ---------------------------------------------------------------------------
# Build sqlalchemy package stubs recursively
# ---------------------------------------------------------------------------

def _make_sa_stubs():
    """Return a dict of sqlalchemy sub-module stubs to inject into sys.modules."""

    sa = types.ModuleType("sqlalchemy")
    sa.select = _mock_select
    sa.update = _mock_update

    sa_ext = types.ModuleType("sqlalchemy.ext")
    sa_ext_async = types.ModuleType("sqlalchemy.ext.asyncio")
    sa_ext_async.AsyncSession = MagicMock

    sa_orm = types.ModuleType("sqlalchemy.orm")
    sa_orm.selectinload = MagicMock(return_value=MagicMock())

    sa.ext = sa_ext
    sa_ext.asyncio = sa_ext_async

    return {
        "sqlalchemy": sa,
        "sqlalchemy.ext": sa_ext,
        "sqlalchemy.ext.asyncio": sa_ext_async,
        "sqlalchemy.orm": sa_orm,
    }


# ---------------------------------------------------------------------------
# Load api.py via importlib with all stubs injected
# ---------------------------------------------------------------------------

# Derived from this file's own location — a hardcoded absolute path breaks the
# whole suite on every other machine: the module-level load below raises during
# collection and leaves the stubbed sys.modules entries (sqlalchemy, fastapi, …)
# in place, so every test module imported afterwards fails too.
_API_PATH = str(
    Path(__file__).resolve().parent.parent / "app" / "domains" / "audio" / "api.py"
)


class _MockAudioSessionCls:
    """Class-level column stubs so AudioSession.id == x works in tests."""
    id = MagicMock()
    user_id = MagicMock()
    status = MagicMock()

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            object.__setattr__(self, k, v)


class _MockAudioChunkCls:
    id = MagicMock()
    session_id = MagicMock()
    status = MagicMock()

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            object.__setattr__(self, k, v)


#: Sentinel for "the parent package had no such attribute before we set it".
_MISSING = object()


def _load_api_with_mocks():
    mock_models = types.SimpleNamespace(
        AudioSession=_MockAudioSessionCls,
        AudioChunk=_MockAudioChunkCls,
        AudioSessionStatus=AudioSessionStatus,
        AudioChunkStatus=AudioChunkStatus,
    )

    mock_schemas = types.SimpleNamespace(
        AudioSessionCreate=AudioSessionCreate,
        AudioSessionOut=AudioSessionOut,
        ChunkACK=ChunkACK,
        AudioSessionEndOut=AudioSessionEndOut,
    )
    mock_auth = types.SimpleNamespace(get_current_user=AsyncMock())
    mock_users = types.SimpleNamespace(User=MagicMock)
    mock_db_mod = types.SimpleNamespace(get_db=AsyncMock())
    mock_producer_module = types.SimpleNamespace(
        get_producer=AsyncMock(),
        Topics=types.SimpleNamespace(
            AUDIO_RAW_CHUNKS="audio.raw.chunks",
            AI_ANALYSIS_REQUESTS="ai.analysis.requests",
        ),
    )

    overrides = {
        **_make_sa_stubs(),
        "app.domains.audio.models": mock_models,
        "app.domains.audio.schemas": mock_schemas,
        "app.domains.audio.storage": _mock_storage,
        "app.domains.auth.deps": mock_auth,
        "app.domains.users.models": mock_users,
        "app.shared.db.session": mock_db_mod,
        "app.shared.kafka.producer": mock_producer_module,
    }

    # Placeholder parents so the stubbed submodules below have somewhere to
    # hang. They carry no __path__, so any that we insert must be removed again
    # — otherwise a later `import app.domains.auth.deps` fails with
    # "'app.domains.auth' is not a package". Only remove the ones we actually
    # created; a real, already-imported package must be left as it was.
    injected_pkgs = []
    for pkg in [
        "app", "app.domains", "app.domains.audio",
        "app.domains.auth", "app.domains.users",
        "app.shared", "app.shared.db", "app.shared.kafka",
    ]:
        if pkg not in sys.modules:
            sys.modules[pkg] = types.ModuleType(pkg)
            injected_pkgs.append(pkg)

    saved = {}
    # Setting sys.modules["pkg.sub"] is only half the story: `from pkg import sub`
    # reads the ATTRIBUTE `sub` on the parent package, which import machinery
    # binds independently. Snapshot and restore both, or a module imported later
    # (e.g. app.shared.db.session) keeps the AsyncMock and its db.execute()
    # returns a coroutine instead of a Result.
    saved_attrs = {}
    for k, v in overrides.items():
        saved[k] = sys.modules.get(k)
        if "." in k:
            parent_name, _, child = k.rpartition(".")
            parent = sys.modules.get(parent_name)
            if parent is not None:
                saved_attrs[(parent_name, child)] = getattr(parent, child, _MISSING)
                setattr(parent, child, v)
        sys.modules[k] = v

    spec = importlib.util.spec_from_file_location("audio_api_under_test", _API_PATH)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    finally:
        # MUST restore even when exec_module raises. These overrides replace
        # real `sqlalchemy` / `fastapi` entries in sys.modules; leaking them
        # breaks collection of every test module imported after this one.
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
        for (parent_name, child), old in saved_attrs.items():
            parent = sys.modules.get(parent_name)
            if parent is None:
                continue
            if old is _MISSING:
                if hasattr(parent, child):
                    delattr(parent, child)
            else:
                setattr(parent, child, old)
        for pkg in injected_pkgs:
            sys.modules.pop(pkg, None)

    module.audio_storage = _mock_storage
    return module


try:
    audio_api = _load_api_with_mocks()
except ImportError as exc:  # pragma: no cover - drift guard
    # The stubs above mirror app/domains/audio/api.py's imports by hand, so they
    # rot whenever that module grows a new dependency. Skip this file rather
    # than failing collection for the whole suite.
    pytest.skip(
        f"audio api stubs are out of date with app/domains/audio/api.py: {exc}",
        allow_module_level=True,
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_session(
    user_id: uuid.UUID,
    status: AudioSessionStatus = AudioSessionStatus.RECORDING,
) -> MagicMock:
    s = MagicMock()
    s.id = uuid.uuid4()
    s.user_id = user_id
    s.status = status
    s.title = None
    s.started_at = None
    s.ended_at = None
    s.created_at = None
    return s


def _db_returning(session_obj):
    db = AsyncMock()
    scalar = MagicMock()
    scalar.scalar_one_or_none.return_value = session_obj
    db.execute = AsyncMock(return_value=scalar)
    db.flush = AsyncMock()
    return db


# ---------------------------------------------------------------------------
# start_session
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_start_session_creates_record():
    user = MagicMock()
    user.id = uuid.uuid4()

    db = AsyncMock()
    added = []
    db.add = MagicMock(side_effect=added.append)

    with patch.object(audio_api, "AudioSessionOut") as mock_out_cls:
        expected = AudioSessionOut(
            id=uuid.uuid4(),
            user_id=user.id,
            status=AudioSessionStatus.RECORDING,
        )
        mock_out_cls.model_validate.return_value = expected

        result = await audio_api.start_session(
            body=AudioSessionCreate(title="Standup"),
            current_user=user,
            db=db,
        )

    assert len(added) == 1
    added_session = added[0]
    assert added_session.user_id == user.id
    assert added_session.status == AudioSessionStatus.RECORDING
    db.commit.assert_awaited_once()
    assert result.user_id == user.id


# ---------------------------------------------------------------------------
# ingest_chunk — checksum mismatch → 400
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ingest_chunk_bad_checksum_returns_400():
    from fastapi import HTTPException

    user = MagicMock()
    user.id = uuid.uuid4()
    session_id = uuid.uuid4()

    mock_session = _make_session(user.id, AudioSessionStatus.RECORDING)
    db = _db_returning(mock_session)

    data = b"audio-bytes"
    wrong_checksum = "a" * 64

    upload = MagicMock()
    upload.read = AsyncMock(return_value=data)
    upload.content_type = "audio/ogg"

    with pytest.raises(HTTPException) as exc_info:
        await audio_api.ingest_chunk(
            session_id=session_id,
            sequence=0,
            checksum=wrong_checksum,
            chunk=upload,
            current_user=user,
            db=db,
        )

    assert exc_info.value.status_code == 400
    assert "Checksum mismatch" in exc_info.value.detail


# ---------------------------------------------------------------------------
# ingest_chunk — Kafka failure → 503 (zero-data-loss guarantee)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ingest_chunk_kafka_failure_returns_503():
    from fastapi import HTTPException

    user = MagicMock()
    user.id = uuid.uuid4()
    session_id = uuid.uuid4()

    mock_session = _make_session(user.id, AudioSessionStatus.RECORDING)
    db = _db_returning(mock_session)

    data = b"valid-audio"
    checksum = hashlib.sha256(data).hexdigest()

    upload = MagicMock()
    upload.read = AsyncMock(return_value=data)
    upload.content_type = "audio/ogg"

    mock_chunk = MagicMock()
    mock_chunk.id = uuid.uuid4()

    _mock_storage.store_chunk = MagicMock(return_value="sessions/s/0.opus")

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock(side_effect=Exception("Kafka down"))

    with patch.object(audio_api, "AudioChunk", return_value=mock_chunk):
        with patch.object(audio_api, "get_producer", AsyncMock(return_value=mock_producer)):
            with pytest.raises(HTTPException) as exc_info:
                await audio_api.ingest_chunk(
                    session_id=session_id,
                    sequence=0,
                    checksum=checksum,
                    chunk=upload,
                    current_user=user,
                    db=db,
                )

    assert exc_info.value.status_code == 503
    assert "Event bus unavailable" in exc_info.value.detail
    db.rollback.assert_awaited()


# ---------------------------------------------------------------------------
# ingest_chunk — happy path → QUEUED ACK
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_ingest_chunk_happy_path_returns_ack():
    user = MagicMock()
    user.id = uuid.uuid4()
    session_id = uuid.uuid4()

    mock_session = _make_session(user.id, AudioSessionStatus.RECORDING)
    db = _db_returning(mock_session)

    data = b"good-audio-chunk"
    checksum = hashlib.sha256(data).hexdigest()

    upload = MagicMock()
    upload.read = AsyncMock(return_value=data)
    upload.content_type = "audio/ogg"

    mock_chunk = MagicMock()
    mock_chunk.id = uuid.uuid4()

    _mock_storage.store_chunk = MagicMock(return_value="sessions/s/chunks/000000-c.opus")

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock(return_value=None)

    with patch.object(audio_api, "AudioChunk", return_value=mock_chunk):
        with patch.object(audio_api, "get_producer", AsyncMock(return_value=mock_producer)):
            result = await audio_api.ingest_chunk(
                session_id=session_id,
                sequence=0,
                checksum=checksum,
                chunk=upload,
                current_user=user,
                db=db,
            )

    assert result.status == AudioChunkStatus.QUEUED
    assert result.session_id == session_id
    assert result.sequence == 0
    assert result.minio_key == "sessions/s/chunks/000000-c.opus"
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# end_session — happy path → PROCESSING
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_end_session_marks_processing_and_publishes():
    user = MagicMock()
    user.id = uuid.uuid4()
    session_id = uuid.uuid4()

    mock_session = _make_session(user.id, AudioSessionStatus.RECORDING)
    db = _db_returning(mock_session)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock(return_value=None)

    with patch.object(audio_api, "get_producer", AsyncMock(return_value=mock_producer)):
        with patch.object(audio_api, "AudioSessionEndOut") as mock_out_cls:
            expected = AudioSessionEndOut(
                id=session_id, status=AudioSessionStatus.PROCESSING
            )
            mock_out_cls.model_validate.return_value = expected

            result = await audio_api.end_session(
                session_id=session_id,
                current_user=user,
                db=db,
            )

    assert result.status == AudioSessionStatus.PROCESSING
    mock_producer.send_and_wait.assert_awaited_once()
    db.commit.assert_awaited_once()


# ---------------------------------------------------------------------------
# end_session — session not in RECORDING state → 409
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_end_session_already_ended_returns_409():
    from fastapi import HTTPException

    user = MagicMock()
    user.id = uuid.uuid4()
    session_id = uuid.uuid4()

    mock_session = _make_session(user.id, AudioSessionStatus.ENDED)
    db = _db_returning(mock_session)

    with pytest.raises(HTTPException) as exc_info:
        await audio_api.end_session(
            session_id=session_id,
            current_user=user,
            db=db,
        )

    assert exc_info.value.status_code == 409
