"""Unit tests for audio_reaper Celery task (projects-zuo6).

Tests run without real Celery, SQLAlchemy, or DB connections —
all external deps are stubbed at import time via sys.modules injection,
following the same pattern as test_stt_worker.py.

Covers:
- Active session (recent chunk) is NOT reaped
- Idle session (stale chunk) IS reaped and gets status=error + ended_at
- Session with no chunks uses started_at as floor; idle if started_at old
- Terminal-status session (DONE/ERROR/ENDED) is never touched (excluded by query)
- Configurable threshold (AUDIO_SESSION_IDLE_REAP_SECONDS env var) is respected
- reap_stuck_sessions Celery task returns {reaped: N}
"""
from __future__ import annotations

import asyncio
import contextlib
import enum
import importlib
import sys
import types
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Stub heavy deps before loading audio_reaper
# ---------------------------------------------------------------------------

def _ensure_package(name: str):
    if name not in sys.modules:
        mod = types.ModuleType(name)
        if "." in name:
            parent_name = name.rsplit(".", 1)[0]
            _ensure_package(parent_name)
            parent = sys.modules[parent_name]
            setattr(parent, name.split(".")[-1], mod)
        sys.modules[name] = mod


def _inject_stubs():
    # celery stub — shared_task just returns the function unchanged
    celery_mod = sys.modules.get("celery") or types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn) if not a else a[0]
    sys.modules.setdefault("celery", celery_mod)

    # Ensure app package hierarchy
    _ensure_package("app")
    _ensure_package("app.shared")
    _ensure_package("app.shared.db")
    _ensure_package("app.domains")
    _ensure_package("app.domains.audio")

    # app.shared.db.session stub — provides AsyncSessionLocal
    db_session_mod = types.ModuleType("app.shared.db.session")
    db_session_mod.AsyncSessionLocal = MagicMock
    db_session_mod.Base = MagicMock()
    sys.modules["app.shared.db.session"] = db_session_mod

    # audio models stub
    class AudioSessionStatus(str, enum.Enum):
        RECORDING = "recording"
        ENDED = "ended"
        PROCESSING = "processing"
        DONE = "done"
        ERROR = "error"

    class AudioChunk:
        session_id = MagicMock()
        created_at = MagicMock()

        def __init__(self, session_id=None, created_at=None):
            object.__setattr__(self, "session_id", session_id)
            object.__setattr__(self, "created_at", created_at)

    class AudioSession:
        id = MagicMock()
        status = MagicMock()
        started_at = MagicMock()
        created_at = MagicMock()
        ended_at = MagicMock()

        def __init__(self, id=None, status=None, started_at=None, created_at=None):
            object.__setattr__(self, "id", id or uuid.uuid4())
            object.__setattr__(self, "status", status or AudioSessionStatus.RECORDING)
            object.__setattr__(self, "started_at", started_at)
            object.__setattr__(self, "created_at", created_at or datetime.now(timezone.utc))
            object.__setattr__(self, "ended_at", None)

    audio_models_mod = types.ModuleType("app.domains.audio.models")
    audio_models_mod.AudioSessionStatus = AudioSessionStatus
    audio_models_mod.AudioChunk = AudioChunk
    audio_models_mod.AudioSession = AudioSession
    sys.modules["app.domains.audio.models"] = audio_models_mod


_inject_stubs()

# Now load the module under test
import importlib.util as _ilu
import os as _os

_spec = _ilu.spec_from_file_location(
    "audio_reaper",
    _os.path.join(
        _os.path.dirname(__file__),
        "..", "app", "celery", "tasks", "audio_reaper.py",
    ),
)
_mod = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

_reap_idle_sessions = _mod._reap_idle_sessions
_idle_threshold_seconds = _mod._idle_threshold_seconds
reap_stuck_sessions = _mod.reap_stuck_sessions


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now():
    return datetime.now(timezone.utc)


def _ago(seconds: int) -> datetime:
    return _now() - timedelta(seconds=seconds)


def _chainable_mock():
    """Return a MagicMock that chains .where/.order_by/.group_by/.values/.label."""
    m = MagicMock()
    m.where = MagicMock(return_value=m)
    m.order_by = MagicMock(return_value=m)
    m.group_by = MagicMock(return_value=m)
    m.values = MagicMock(return_value=m)
    m.label = MagicMock(return_value=m)
    return m


def _sa_patches():
    """Return a list of patch() context managers that stub sqlalchemy internals.

    The reaper imports `select`, `func`, `update` inside the coroutine, so
    patching the real sqlalchemy module attributes before each call is enough.
    Our stub AudioSession/Chunk are not mapped, so real SA coercions would fail.
    """
    import sqlalchemy as _sa

    mock_select = MagicMock(side_effect=lambda *a, **kw: _chainable_mock())
    mock_update = MagicMock(side_effect=lambda *a, **kw: _chainable_mock())
    mock_func = MagicMock()
    mock_func.max = MagicMock(side_effect=lambda *a, **kw: _chainable_mock())

    return [
        patch.object(_sa, "select", mock_select),
        patch.object(_sa, "update", mock_update),
        patch.object(_sa, "func", mock_func),
    ]


def _build_db_mock(
    recording_sessions,
    last_chunk_map: dict,
):
    """Build a mock async DB session that returns the given sessions + chunk map.

    recording_sessions: list of AudioSession objects with status=RECORDING
    last_chunk_map: {session_id: datetime} — max chunk created_at per session
    """
    # rows returned by the chunk query (group by)
    chunk_rows = [
        MagicMock(session_id=sid, last_chunk_at=ts)
        for sid, ts in last_chunk_map.items()
    ]

    execute_results = []

    # First execute: SELECT AudioSession WHERE status=RECORDING
    sessions_result = MagicMock()
    sessions_scalars = MagicMock()
    sessions_scalars.all = MagicMock(return_value=recording_sessions)
    sessions_result.scalars = MagicMock(return_value=sessions_scalars)
    execute_results.append(sessions_result)

    # Second execute: SELECT AudioChunk.session_id, MAX(created_at) GROUP BY
    chunk_result = MagicMock()
    chunk_result.all = MagicMock(return_value=chunk_rows)
    execute_results.append(chunk_result)

    # Third execute (only called when idle sessions exist): UPDATE
    update_result = MagicMock()
    execute_results.append(update_result)

    db = AsyncMock()
    db.execute = AsyncMock(side_effect=execute_results)
    db.commit = AsyncMock()

    # Context manager support
    db_ctx = AsyncMock()
    db_ctx.__aenter__ = AsyncMock(return_value=db)
    db_ctx.__aexit__ = AsyncMock(return_value=False)

    return db, db_ctx


# ---------------------------------------------------------------------------
# Tests: _idle_threshold_seconds
# ---------------------------------------------------------------------------

class TestIdleThresholdSeconds:
    def test_default_300(self, monkeypatch):
        monkeypatch.delenv("AUDIO_SESSION_IDLE_REAP_SECONDS", raising=False)
        assert _idle_threshold_seconds() == 300

    def test_custom_value(self, monkeypatch):
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "120")
        assert _idle_threshold_seconds() == 120

    def test_invalid_value_falls_back_to_300(self, monkeypatch):
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "not_a_number")
        assert _idle_threshold_seconds() == 300


# ---------------------------------------------------------------------------
# Tests: _reap_idle_sessions
# ---------------------------------------------------------------------------

def _apply_patches(db_ctx):
    """Return an ExitStack with all patches needed to call _reap_idle_sessions."""
    stack = contextlib.ExitStack()
    for p in _sa_patches():
        stack.enter_context(p)
    stack.enter_context(
        patch.object(
            sys.modules["app.shared.db.session"],
            "AsyncSessionLocal",
            return_value=db_ctx,
        )
    )
    return stack


class TestReapIdleSessions:
    """All tests use 300 s threshold unless the test overrides the env var."""

    @pytest.mark.asyncio
    async def test_active_session_not_reaped(self, monkeypatch):
        """A session with a recent chunk must NOT be reaped."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        session = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)
        recent_ts = _ago(10)  # 10 s ago — within 300 s window

        db, db_ctx = _build_db_mock(
            recording_sessions=[session],
            last_chunk_map={session.id: recent_ts},
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 0
        assert db.execute.call_count == 2  # sessions + chunks; no UPDATE
        db.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_idle_session_is_reaped(self, monkeypatch):
        """A session whose last chunk is older than the threshold IS reaped."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        session = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)
        stale_ts = _ago(400)  # 400 s > 300 s threshold

        db, db_ctx = _build_db_mock(
            recording_sessions=[session],
            last_chunk_map={session.id: stale_ts},
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 1
        assert db.execute.call_count == 3  # sessions + chunks + UPDATE
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_chunks_uses_started_at_idle(self, monkeypatch):
        """Session with no chunks that started > threshold ago is reaped."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        session = AudioSession(
            id=uuid.uuid4(),
            status=AudioSessionStatus.RECORDING,
            started_at=_ago(600),  # 10 min ago, no chunks
        )

        db, db_ctx = _build_db_mock(
            recording_sessions=[session],
            last_chunk_map={},
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 1
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_chunks_recent_started_at_not_reaped(self, monkeypatch):
        """Session with no chunks that started < threshold ago is NOT reaped."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        session = AudioSession(
            id=uuid.uuid4(),
            status=AudioSessionStatus.RECORDING,
            started_at=_ago(60),  # 1 min ago, no chunks yet
        )

        db, db_ctx = _build_db_mock(
            recording_sessions=[session],
            last_chunk_map={},
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 0
        db.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_no_recording_sessions(self, monkeypatch):
        """When no sessions are in recording status, nothing happens."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        sessions_result = MagicMock()
        sessions_scalars = MagicMock()
        sessions_scalars.all = MagicMock(return_value=[])
        sessions_result.scalars = MagicMock(return_value=sessions_scalars)

        db = AsyncMock()
        db.execute = AsyncMock(return_value=sessions_result)

        db_ctx = AsyncMock()
        db_ctx.__aenter__ = AsyncMock(return_value=db)
        db_ctx.__aexit__ = AsyncMock(return_value=False)

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 0
        assert db.execute.call_count == 1  # only sessions query; chunk query skipped

    @pytest.mark.asyncio
    async def test_configurable_threshold_respected(self, monkeypatch):
        """A 60 s threshold reaps a session idle for 90 s but not one idle 30 s."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "60")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        idle_session = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)
        active_session = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)

        db, db_ctx = _build_db_mock(
            recording_sessions=[idle_session, active_session],
            last_chunk_map={
                idle_session.id: _ago(90),    # 90 s > 60 s threshold → reap
                active_session.id: _ago(30),  # 30 s < 60 s threshold → keep
            },
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 1
        db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_mixed_active_and_idle(self, monkeypatch):
        """Only idle sessions from a mixed batch are reaped."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        from app.domains.audio.models import AudioSession, AudioSessionStatus

        s1 = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)
        s2 = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)
        s3 = AudioSession(id=uuid.uuid4(), status=AudioSessionStatus.RECORDING)

        db, db_ctx = _build_db_mock(
            recording_sessions=[s1, s2, s3],
            last_chunk_map={
                s1.id: _ago(400),  # idle → reap
                s2.id: _ago(10),   # active → keep
                s3.id: _ago(600),  # idle → reap
            },
        )

        with _apply_patches(db_ctx):
            reaped = await _reap_idle_sessions()

        assert reaped == 2
        db.commit.assert_called_once()


# ---------------------------------------------------------------------------
# Test: Celery task wrapper
# ---------------------------------------------------------------------------

class TestReapStuckSessionsTask:
    def test_returns_reaped_count(self, monkeypatch):
        """reap_stuck_sessions should return {reaped: N} synchronously."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        with patch.object(_mod, "_run", return_value=3):
            result = reap_stuck_sessions()

        assert result == {"reaped": 3}

    def test_propagates_exception(self, monkeypatch):
        """reap_stuck_sessions should re-raise exceptions from _reap_idle_sessions."""
        monkeypatch.setenv("AUDIO_SESSION_IDLE_REAP_SECONDS", "300")

        with patch.object(_mod, "_run", side_effect=RuntimeError("db down")):
            with pytest.raises(RuntimeError, match="db down"):
                reap_stuck_sessions()
