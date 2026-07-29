"""Unit tests for the STT Celery worker (projects-i33a / projects-jzm2).

Tests run without real Kafka, MinIO, faster-whisper, Gemini, or Celery
installed locally — all external deps are stubbed at import time via
sys.modules injection (same pattern as test_audio_api.py).

Covers:
- _transcribe_bytes_gemini: happy path with mocked Gemini client
- _transcribe_bytes_gemini: retries on 429 then succeeds
- _transcribe_bytes_gemini: raises after max retries exceeded
- _transcribe_bytes (dispatch): routes to gemini/whisper via STT_PROVIDER env
- _transcribe_bytes (whisper compat): calls model, joins segment texts
- _transcribe_bytes (whisper compat): empty segments → empty string
- _handle_chunk_message: happy path (fetch + transcribe + DB + partial Kafka)
- _handle_chunk_message: empty transcript → skip DB and Kafka
- _handle_chunk_message: MinIO fetch failure → graceful skip
- _handle_session_end: merges partials, saves final, marks DONE, Kafka publish
- _handle_session_end: no partials → session marked DONE without final publish
"""
from __future__ import annotations

import asyncio
import importlib.util
import sys
import types
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests._stub_isolation import StubRecorder

# ---------------------------------------------------------------------------
# Stub heavy deps before loading stt_worker
#
# Every injection goes through this recorder and is undone after the module
# under test is loaded — otherwise the stubs (notably app.shared.db.session)
# stay in sys.modules and break every real test module collected afterwards.
# ---------------------------------------------------------------------------

_stubs = StubRecorder()


def _inject_stubs():
    # celery stub — shared_task just returns the function unchanged
    celery_mod = types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn) if not a else a[0]
    _stubs.set("celery", celery_mod)

    # aiokafka stub
    aio_mod = types.ModuleType("aiokafka")
    aio_mod.AIOKafkaConsumer = MagicMock
    _stubs.set("aiokafka", aio_mod)

    # faster_whisper stub — will be monkeypatched per test
    fw_mod = types.ModuleType("faster_whisper")
    fw_mod.WhisperModel = MagicMock
    _stubs.set("faster_whisper", fw_mod)

    # google.genai stub — used by _transcribe_bytes_gemini
    google_mod = types.ModuleType("google")
    google_mod.__path__ = []
    _stubs.set("google", google_mod)

    genai_mod = types.ModuleType("google.genai")
    genai_mod.Client = MagicMock
    _stubs.set("google.genai", genai_mod)

    gtypes_mod = types.ModuleType("google.genai.types")
    # Part.from_bytes returns a simple stub
    _part_stub = MagicMock()
    _part_cls = MagicMock()
    _part_cls.from_bytes = MagicMock(return_value=_part_stub)
    gtypes_mod.Part = _part_cls
    _stubs.set("google.genai.types", gtypes_mod)

    # minio stub
    minio_mod = types.ModuleType("minio")
    minio_mod.Minio = MagicMock
    _stubs.set("minio", minio_mod)

    # app.shared.db.session stub — provides AsyncSessionLocal
    _ensure_package("app")
    _ensure_package("app.shared")
    _ensure_package("app.shared.db")
    db_session_mod = types.ModuleType("app.shared.db.session")
    db_session_mod.AsyncSessionLocal = MagicMock  # overridden per test via patch
    db_session_mod.Base = MagicMock()
    db_session_mod.get_db = MagicMock()
    _stubs.set("app.shared.db.session", db_session_mod)

    # app.shared.kafka.producer stub — provides get_producer and Topics
    _ensure_package("app.shared.kafka")
    producer_mod = types.ModuleType("app.shared.kafka.producer")
    producer_mod.get_producer = AsyncMock()
    class _Topics:
        AUDIO_TRANSCRIPTS_PARTIAL = "audio.transcripts.partial"
        AUDIO_TRANSCRIPTS_FINAL = "audio.transcripts.final"
        AUDIO_RAW_CHUNKS = "audio.raw.chunks"
        AUDIO_RAW_CHUNKS_DLQ = "audio.raw.chunks.dlq"
        AI_ANALYSIS_REQUESTS = "ai.analysis.requests"
    producer_mod.Topics = _Topics
    _stubs.set("app.shared.kafka.producer", producer_mod)

    # app.shared.core.config stub — provides Settings flags used by stt_worker
    _ensure_package("app.shared.core")
    config_mod = types.ModuleType("app.shared.core.config")
    class _Settings:
        STT_PROVIDER = "gemini"
        STT_LANGUAGE = "uz"
        STT_FULL_FILE_AT_END = True
        STT_PARTIALS_ENABLED = True
        GEMINI_INLINE_AUDIO_MAX_BYTES = 19 * 1024 * 1024
        KAFKA_BOOTSTRAP_SERVERS = "kafka:29092"
    config_mod.settings = _Settings()
    _stubs.set("app.shared.core.config", config_mod)


    # app.domains.audio.models stub — provides AudioTranscript, AudioSession, enums
    import enum as _enum

    class AudioSessionStatus(str, _enum.Enum):
        RECORDING = "recording"
        ENDED = "ended"
        PROCESSING = "processing"
        DONE = "done"
        ERROR = "error"

    class AudioChunkStatus(str, _enum.Enum):
        PENDING = "pending"
        STORED = "stored"
        QUEUED = "queued"
        ERROR = "error"

    _col = MagicMock()  # generic column stub that supports == comparisons

    class AudioTranscript:
        # Class-level column stubs (ORM usage: AudioTranscript.session_id == x)
        session_id = MagicMock()
        is_final = MagicMock()
        created_at = MagicMock()
        chunk_sequence = MagicMock()
        text = MagicMock()
        id = MagicMock()

        def __init__(
            self,
            session_id=None,
            text=None,
            is_final=True,
            chunk_sequence=None,
            start_time=None,
            end_time=None,
            word_timestamps=None,
        ):
            # Instance attributes override class ones
            object.__setattr__(self, "session_id", session_id)
            object.__setattr__(self, "text", text)
            object.__setattr__(self, "is_final", is_final)
            object.__setattr__(self, "chunk_sequence", chunk_sequence)
            object.__setattr__(self, "start_time", start_time)
            object.__setattr__(self, "end_time", end_time)
            object.__setattr__(self, "word_timestamps", word_timestamps)
            object.__setattr__(self, "id", None)

    class AudioChunk:
        pass

    class AudioSession:
        id = MagicMock()

    _ensure_package("app.domains")
    _ensure_package("app.domains.audio")
    audio_models_mod = types.ModuleType("app.domains.audio.models")
    audio_models_mod.AudioSessionStatus = AudioSessionStatus
    audio_models_mod.AudioChunkStatus = AudioChunkStatus
    audio_models_mod.AudioTranscript = AudioTranscript
    audio_models_mod.AudioChunk = AudioChunk
    audio_models_mod.AudioSession = AudioSession
    _stubs.set("app.domains.audio.models", audio_models_mod)

    # app.domains.audio.storage stub — provides _audio_client, AUDIO_BUCKET
    audio_storage_mod = types.ModuleType("app.domains.audio.storage")
    audio_storage_mod._audio_client = MagicMock()
    audio_storage_mod.AUDIO_BUCKET = "audio-chunks"
    _stubs.set("app.domains.audio.storage", audio_storage_mod)

    # sqlalchemy.select stub — stt_worker uses `from sqlalchemy import select`
    # inside the async functions. We override it with a no-op MagicMock so
    # db.execute(select(...).where(...)) never hits real SQLAlchemy coercions.
    #
    # This mutates an attribute on the REAL, already-imported sqlalchemy module
    # (not a sys.modules replacement), so StubRecorder can't track it via
    # set()/force() — those only snapshot sys.modules entries and parent-package
    # attribute bindings. Route it through the recorder's attr-patch helper so
    # it is undone by the same restore()/reinstall() lifecycle as everything
    # else, instead of leaking into every test module collected afterwards
    # (this was the actual remaining cause of samaradorlik-u7n's
    # `sqlalchemy.exc.ArgumentError: ... got <MagicMock ...>` symptom in
    # test_task_files.py when stt_worker's stubs ran first).
    import sqlalchemy as _sa

    def _mock_select(*args, **kwargs):
        m = MagicMock()
        m.where = MagicMock(return_value=m)
        m.order_by = MagicMock(return_value=m)
        return m

    _stubs.patch_attr(_sa, "select", _mock_select)


def _ensure_package(name: str):
    _stubs.ensure_package(name)


_inject_stubs()

# ---------------------------------------------------------------------------
# Load stt_worker module directly (bypass app.celery.__init__)
# ---------------------------------------------------------------------------

import pathlib

_stt_path = (
    pathlib.Path(__file__).parent.parent
    / "app" / "celery" / "tasks" / "stt_worker.py"
)
_spec = importlib.util.spec_from_file_location("stt_worker_isolated", _stt_path)
_mod = importlib.util.module_from_spec(_spec)
try:
    _spec.loader.exec_module(_mod)
finally:
    # MUST restore even if exec_module raises, or the leaked stubs take down
    # collection of every test module imported after this one.
    _stubs.restore()


@pytest.fixture(autouse=True)
def _stub_modules():
    """Re-install the stubs for the duration of each test, then remove them.

    The module under test was already loaded above and holds direct references
    to the stubs, but several tests also reach into sys.modules at runtime —
    `patch("app.shared.db.session.AsyncSessionLocal")`,
    `sys.modules["app.shared.core.config"].settings` — so the entries have to
    be present while a test runs. Scoping them to the test (instead of leaving
    them installed at import time) keeps them out of the way of every other
    test module in the session.
    """
    _stubs.reinstall()
    try:
        yield
    finally:
        _stubs.restore()

# Convenience aliases
_transcribe_bytes = _mod._transcribe_bytes
_fetch_chunk_bytes = _mod._fetch_chunk_bytes
# _handle_chunk_message was removed in projects-cynn (Gemini batch migration).
# Per-chunk STT is replaced by the finalize-worker batch flow. Tests that
# referenced this function are marked xfail below.
_handle_chunk_message = getattr(_mod, "_handle_chunk_message", None)
_handle_session_end = getattr(_mod, "_handle_session_end", None)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SESSION_ID = str(uuid.uuid4())
CHUNK_ID = str(uuid.uuid4())
TRANSCRIPT_ID = str(uuid.uuid4())
SEQUENCE = 2
MINIO_KEY = f"sessions/{SESSION_ID}/chunks/000002-{CHUNK_ID}.opus"
AUDIO_BYTES = b"\x00\xff" * 512
TEXT = "Bu bir sinov matni."


def _seg(text: str, start: float = 0.0, end: float = 1.0):
    """Minimal faster-whisper segment stub with required timing attributes."""
    return SimpleNamespace(text=text, start=start, end=end, words=None)


# ---------------------------------------------------------------------------
# _transcribe_bytes_gemini — Gemini path unit tests
# ---------------------------------------------------------------------------

def test_gemini_transcribe_happy_path(monkeypatch):
    """_transcribe_bytes_gemini: mocked client returns text."""
    fake_response = SimpleNamespace(
        text=" Salom dunyo ",
        usage_metadata=None,
    )
    mock_client = MagicMock()
    mock_client.models.generate_content.return_value = fake_response
    monkeypatch.setattr(_mod, "_get_gemini_client", lambda: mock_client)
    monkeypatch.setenv("STT_PROVIDER", "gemini")

    text, seg_start, seg_end, words = _mod._transcribe_bytes_gemini(AUDIO_BYTES, language="uz")
    assert text == "Salom dunyo"
    assert seg_start is None
    assert seg_end is None
    assert words is None
    mock_client.models.generate_content.assert_called_once()


def test_gemini_transcribe_retries_on_429(monkeypatch):
    """_transcribe_bytes_gemini: retries on 429, succeeds on second attempt."""
    good_response = SimpleNamespace(text="Matn", usage_metadata=None)
    call_count = {"n": 0}

    def side_effect(*args, **kwargs):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")
        return good_response

    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = side_effect
    monkeypatch.setattr(_mod, "_get_gemini_client", lambda: mock_client)
    monkeypatch.setattr(_mod.time, "sleep", lambda s: None)  # skip real sleep

    text, _, _, _ = _mod._transcribe_bytes_gemini(AUDIO_BYTES, language="uz")
    assert text == "Matn"
    assert call_count["n"] == 2


def test_gemini_transcribe_raises_after_max_retries(monkeypatch):
    """_transcribe_bytes_gemini: exhausted retries on 5xx → _TransientSTTError."""
    mock_client = MagicMock()
    mock_client.models.generate_content.side_effect = RuntimeError("503 unavailable")
    monkeypatch.setattr(_mod, "_get_gemini_client", lambda: mock_client)
    monkeypatch.setattr(_mod.time, "sleep", lambda s: None)

    with pytest.raises(_mod._TransientSTTError, match="503"):
        _mod._transcribe_bytes_gemini(AUDIO_BYTES, language="uz")


def test_transcribe_bytes_dispatches_to_gemini(monkeypatch):
    """_transcribe_bytes dispatcher: STT_PROVIDER=gemini calls _transcribe_bytes_gemini."""
    called = {"gemini": False, "whisper": False}

    def fake_gemini(data, language=None, mime_type="audio/ogg"):
        called["gemini"] = True
        return ("gemini_text", None, None, None)

    def fake_whisper(data, language=None):
        called["whisper"] = True
        return ("whisper_text", 0.0, 1.0, None)

    monkeypatch.setattr(_mod, "_transcribe_bytes_gemini", fake_gemini)
    monkeypatch.setattr(_mod, "_transcribe_bytes_whisper", fake_whisper)
    monkeypatch.setenv("STT_PROVIDER", "gemini")

    text, _, _, _ = _transcribe_bytes(AUDIO_BYTES)
    assert text == "gemini_text"
    assert called["gemini"] is True
    assert called["whisper"] is False


def test_transcribe_bytes_dispatches_to_whisper(monkeypatch):
    """_transcribe_bytes dispatcher: STT_PROVIDER=whisper calls _transcribe_bytes_whisper."""
    called = {"gemini": False, "whisper": False}

    def fake_gemini(data, language=None, mime_type="audio/ogg"):
        called["gemini"] = True
        return ("gemini_text", None, None, None)

    def fake_whisper(data, language=None):
        called["whisper"] = True
        return ("whisper_text", 0.0, 1.0, None)

    monkeypatch.setattr(_mod, "_transcribe_bytes_gemini", fake_gemini)
    monkeypatch.setattr(_mod, "_transcribe_bytes_whisper", fake_whisper)
    monkeypatch.setenv("STT_PROVIDER", "whisper")

    text, _, _, _ = _transcribe_bytes(AUDIO_BYTES)
    assert text == "whisper_text"
    assert called["whisper"] is True
    assert called["gemini"] is False


# ---------------------------------------------------------------------------
# _transcribe_bytes_whisper — whisper compat tests
# ---------------------------------------------------------------------------

def test_transcribe_bytes_joins_segments(monkeypatch):
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (
        [_seg("Salom,", start=0.0, end=0.5), _seg(" dunyo!", start=0.5, end=1.0)],
        SimpleNamespace(language="uz"),
    )
    monkeypatch.setattr(_mod, "_get_whisper_model", lambda: mock_model)
    monkeypatch.setenv("STT_PROVIDER", "whisper")

    text, seg_start, seg_end, words = _mod._transcribe_bytes_whisper(AUDIO_BYTES)
    assert text == "Salom, dunyo!"
    assert seg_start == 0.0
    assert seg_end == 1.0


def test_transcribe_bytes_empty_segments(monkeypatch):
    mock_model = MagicMock()
    mock_model.transcribe.return_value = ([], SimpleNamespace(language="uz"))
    monkeypatch.setattr(_mod, "_get_whisper_model", lambda: mock_model)
    monkeypatch.setenv("STT_PROVIDER", "whisper")

    text, seg_start, seg_end, words = _mod._transcribe_bytes_whisper(AUDIO_BYTES)
    assert text == ""
    assert seg_start is None
    assert seg_end is None
    assert words is None


def test_transcribe_bytes_passes_language(monkeypatch):
    mock_model = MagicMock()
    mock_model.transcribe.return_value = (
        [_seg("text")], SimpleNamespace(language="uz")
    )
    monkeypatch.setattr(_mod, "_get_whisper_model", lambda: mock_model)
    monkeypatch.setenv("STT_PROVIDER", "whisper")

    _mod._transcribe_bytes_whisper(AUDIO_BYTES, language="uz")
    _, kwargs = mock_model.transcribe.call_args
    assert kwargs.get("language") == "uz"


# ---------------------------------------------------------------------------
# _handle_chunk_message — happy path
# Skipped: _handle_chunk_message removed in projects-cynn (Gemini batch migration)
# ---------------------------------------------------------------------------

@pytest.mark.skip(reason="_handle_chunk_message removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_message_happy_path(monkeypatch):
    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", lambda key: AUDIO_BYTES)
    monkeypatch.setattr(_mod, "_transcribe_bytes", lambda data, **kw: (TEXT, 0.0, 2.0, None))

    added = []
    mock_transcript = SimpleNamespace(id=uuid.UUID(TRANSCRIPT_ID))

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            added.append(obj)
        async def commit(self):
            pass
        async def refresh(self, obj):
            obj.id = uuid.UUID(TRANSCRIPT_ID)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_chunk_message({
            "session_id": SESSION_ID,
            "chunk_id": CHUNK_ID,
            "sequence": SEQUENCE,
            "minio_key": MINIO_KEY,
            "user_id": "user-1",
        })

    assert len(added) == 1
    mock_producer.send_and_wait.assert_awaited_once()
    topic = mock_producer.send_and_wait.call_args[0][0]
    assert topic == "audio.transcripts.partial"
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["text"] == TEXT
    assert payload["session_id"] == SESSION_ID


# ---------------------------------------------------------------------------
# _handle_chunk_message — empty transcription → skip
# ---------------------------------------------------------------------------

@pytest.mark.skip(reason="_handle_chunk_message removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_message_empty_transcript_skips(monkeypatch):
    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", lambda key: AUDIO_BYTES)
    monkeypatch.setattr(_mod, "_transcribe_bytes", lambda data, **kw: ("", None, None, None))

    added = []

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            added.append(obj)

    mock_producer = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_chunk_message({
            "session_id": SESSION_ID,
            "chunk_id": CHUNK_ID,
            "sequence": SEQUENCE,
            "minio_key": MINIO_KEY,
            "user_id": "user-1",
        })

    assert added == []
    mock_producer.send_and_wait.assert_not_awaited()


# ---------------------------------------------------------------------------
# _handle_chunk_message — MinIO failure → graceful skip
# ---------------------------------------------------------------------------

@pytest.mark.skip(reason="_handle_chunk_message removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_message_minio_transient_raises(monkeypatch):
    """Transient MinIO error (no '404' in message) → _TransientSTTError raised, no commit."""
    def boom(key):
        raise ConnectionError("MinIO unavailable")

    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", boom)

    added = []

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            added.append(obj)

    mock_producer = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        with pytest.raises(_mod._TransientSTTError):
            await _handle_chunk_message({
                "session_id": SESSION_ID,
                "chunk_id": CHUNK_ID,
                "sequence": SEQUENCE,
                "minio_key": MINIO_KEY,
                "user_id": "user-1",
            })

    assert added == []
    mock_producer.send_and_wait.assert_not_awaited()


@pytest.mark.skip(reason="_handle_chunk_message removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_message_minio_404_routes_to_dlq(monkeypatch):
    """MinIO 404 (key not found) → permanent failure → DLQ published, returns 'dlq'."""
    def boom(key):
        raise Exception("NoSuchKey: the key does not exist")

    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", boom)

    dlq_payloads = []

    async def fake_dlq(payload, error):
        dlq_payloads.append((payload, error))

    monkeypatch.setattr(_mod, "_publish_to_dlq", fake_dlq)

    mock_producer = AsyncMock()
    msg = {
        "session_id": SESSION_ID,
        "chunk_id": CHUNK_ID,
        "sequence": SEQUENCE,
        "minio_key": MINIO_KEY,
        "user_id": "user-1",
    }

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        result = await _handle_chunk_message(msg)

    assert result == "dlq"
    assert len(dlq_payloads) == 1
    assert dlq_payloads[0][0]["chunk_id"] == CHUNK_ID
    assert "NoSuchKey" in dlq_payloads[0][1]
    mock_producer.send_and_wait.assert_not_awaited()


# ---------------------------------------------------------------------------
# _handle_session_end — happy path: merge partials → final + DONE
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_handle_session_end_merges_and_publishes(monkeypatch):
    """Legacy mode: two partial transcripts → merged final transcript published."""
    # Force legacy partials-merge path
    _settings = sys.modules["app.shared.core.config"].settings
    monkeypatch.setattr(_settings, "STT_FULL_FILE_AT_END", False)
    # Import real enums from a lightweight path
    from app.domains.audio.models import AudioSessionStatus

    partial_1 = SimpleNamespace(text="Salom,", created_at=1)
    partial_2 = SimpleNamespace(text=" dunyo!", created_at=2)

    mock_session = MagicMock()
    mock_session.id = uuid.UUID(SESSION_ID)
    mock_session.status = AudioSessionStatus.PROCESSING

    added = []

    call_n = {"n": 0}

    class FakeResult:
        def __init__(self, items):
            self._items = items

        def scalars(self):
            return self

        def all(self):
            return self._items

        def scalar_one_or_none(self):
            return self._items

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            added.append(obj)
        async def commit(self):
            pass
        async def refresh(self, obj):
            obj.id = uuid.UUID(TRANSCRIPT_ID)
        async def execute(self, stmt):
            call_n["n"] += 1
            if call_n["n"] == 1:
                return FakeResult([partial_1, partial_2])
            return FakeResult(mock_session)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    # AudioSessionStatus must be importable inside the async function
    # — already imported above, so no patching needed.

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_session_end({
            "session_id": SESSION_ID,
            "user_id": "user-1",
        })

    assert len(added) == 1  # final AudioTranscript
    assert mock_session.status == AudioSessionStatus.DONE
    mock_producer.send_and_wait.assert_awaited_once()
    topic = mock_producer.send_and_wait.call_args[0][0]
    assert topic == "audio.transcripts.final"
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert "Salom," in payload["text"]
    assert "dunyo!" in payload["text"]
    assert payload["partial_count"] == 2


# ---------------------------------------------------------------------------
# _handle_session_end — no partials → mark DONE only
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_handle_session_end_no_partials_marks_done(monkeypatch):
    # Force legacy partials-merge path so the no-partials branch is exercised
    _settings = sys.modules["app.shared.core.config"].settings
    monkeypatch.setattr(_settings, "STT_FULL_FILE_AT_END", False)
    from app.domains.audio.models import AudioSessionStatus

    mock_session = MagicMock()
    mock_session.id = uuid.UUID(SESSION_ID)
    mock_session.status = AudioSessionStatus.PROCESSING

    call_n = {"n": 0}

    class FakeResult:
        def __init__(self, items):
            self._items = items
        def scalars(self):
            return self
        def all(self):
            return self._items
        def scalar_one_or_none(self):
            return self._items

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            pass
        async def commit(self):
            pass
        async def refresh(self, obj):
            pass
        async def execute(self, stmt):
            call_n["n"] += 1
            if call_n["n"] == 1:
                return FakeResult([])  # no partials
            return FakeResult(mock_session)

    mock_producer = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_session_end({
            "session_id": SESSION_ID,
            "user_id": "user-1",
        })

    assert mock_session.status == AudioSessionStatus.DONE
    mock_producer.send_and_wait.assert_not_awaited()


# ---------------------------------------------------------------------------
# Offset commit policy — manual commit tests (projects-rfx3)
# ---------------------------------------------------------------------------

@pytest.mark.skip(reason="_handle_chunk_message/_publish_to_dlq removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_transient_transcribe_failure_no_commit(monkeypatch):
    """_TransientSTTError from transcribe → raised by handler so consumer skips commit."""
    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", lambda key: AUDIO_BYTES)

    def boom(data, **kw):
        raise _mod._TransientSTTError("Gemini 429 exhausted")

    monkeypatch.setattr(_mod, "_transcribe_bytes", boom)

    mock_producer = AsyncMock()

    class FakeDB:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        with pytest.raises(_mod._TransientSTTError):
            await _handle_chunk_message({
                "session_id": SESSION_ID,
                "chunk_id": CHUNK_ID,
                "sequence": SEQUENCE,
                "minio_key": MINIO_KEY,
                "user_id": "user-1",
            })

    # No Kafka publish of any kind (not partial, not DLQ)
    mock_producer.send_and_wait.assert_not_awaited()


@pytest.mark.skip(reason="_handle_chunk_message/_publish_to_dlq removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_permanent_gemini_4xx_routes_dlq(monkeypatch):
    """Gemini 4xx (non-429) after retries → _PermanentSTTError → DLQ published, returns 'dlq'."""
    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", lambda key: AUDIO_BYTES)

    def boom(data, **kw):
        raise _mod._PermanentSTTError("Gemini 404 model not found")

    monkeypatch.setattr(_mod, "_transcribe_bytes", boom)

    dlq_payloads: list = []

    async def fake_dlq(payload, error):
        dlq_payloads.append((payload, error))

    monkeypatch.setattr(_mod, "_publish_to_dlq", fake_dlq)

    mock_producer = AsyncMock()

    class FakeDB:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        result = await _handle_chunk_message({
            "session_id": SESSION_ID,
            "chunk_id": CHUNK_ID,
            "sequence": SEQUENCE,
            "minio_key": MINIO_KEY,
            "user_id": "user-1",
        })

    assert result == "dlq"
    assert len(dlq_payloads) == 1
    assert "404 model not found" in dlq_payloads[0][1]
    # No partial transcript published
    mock_producer.send_and_wait.assert_not_awaited()


# ---------------------------------------------------------------------------
# _handle_session_end — full-file mode (STT_FULL_FILE_AT_END=True)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_handle_session_end_full_file_mode_publishes(monkeypatch):
    """Full-file mode: _finalise_via_full_file runs, transcript persisted + published."""
    from app.domains.audio.models import AudioSessionStatus

    _settings = sys.modules["app.shared.core.config"].settings
    monkeypatch.setattr(_settings, "STT_FULL_FILE_AT_END", True)

    # Stub the synchronous helper so we exercise the orchestration only
    def fake_finalise(session_id):
        assert session_id == SESSION_ID
        return ("Salom dunyo, bu yig'ilish matni.", 12, 1_400_000)

    monkeypatch.setattr(_mod, "_finalise_via_full_file", fake_finalise)

    mock_session = MagicMock()
    mock_session.id = uuid.UUID(SESSION_ID)
    mock_session.status = AudioSessionStatus.PROCESSING

    added = []

    class FakeResult:
        def __init__(self, item):
            self._item = item
        def scalar_one_or_none(self):
            return self._item

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            added.append(obj)
        async def commit(self):
            pass
        async def refresh(self, obj):
            obj.id = uuid.UUID(TRANSCRIPT_ID)
        async def execute(self, stmt):
            return FakeResult(mock_session)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_session_end({
            "session_id": SESSION_ID,
            "user_id": "user-1",
        })

    assert len(added) == 1
    assert added[0].is_final is True
    assert added[0].text.startswith("Salom dunyo")
    assert mock_session.status == AudioSessionStatus.DONE
    mock_producer.send_and_wait.assert_awaited_once()
    topic = mock_producer.send_and_wait.call_args[0][0]
    assert topic == "audio.transcripts.final"
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["partial_count"] == 12
    assert payload["text"].startswith("Salom dunyo")


@pytest.mark.asyncio
async def test_handle_session_end_full_file_mode_no_chunks_marks_error(monkeypatch):
    """Full-file mode: _PermanentSTTError from finalise → session marked ERROR, no publish."""
    from app.domains.audio.models import AudioSessionStatus

    _settings = sys.modules["app.shared.core.config"].settings
    monkeypatch.setattr(_settings, "STT_FULL_FILE_AT_END", True)

    def fake_finalise(session_id):
        raise _mod._PermanentSTTError(f"no chunks in MinIO for session={session_id}")

    monkeypatch.setattr(_mod, "_finalise_via_full_file", fake_finalise)

    mock_session = MagicMock()
    mock_session.status = AudioSessionStatus.PROCESSING

    class FakeResult:
        def scalar_one_or_none(self):
            return mock_session

    class FakeDB:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return False
        def add(self, obj):
            raise AssertionError("should not add a transcript on permanent failure")
        async def commit(self):
            pass
        async def refresh(self, obj):
            pass
        async def execute(self, stmt):
            return FakeResult()

    mock_producer = AsyncMock()

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _handle_session_end({
            "session_id": SESSION_ID,
            "user_id": "user-1",
        })

    assert mock_session.status == AudioSessionStatus.ERROR
    mock_producer.send_and_wait.assert_not_awaited()


@pytest.mark.skip(reason="_handle_chunk_message removed in projects-cynn (Gemini batch)")
@pytest.mark.asyncio
async def test_handle_chunk_message_skipped_when_partials_disabled(monkeypatch):
    """STT_PARTIALS_ENABLED=False → chunk handler returns 'ok' without touching MinIO/Gemini."""
    _settings = sys.modules["app.shared.core.config"].settings
    monkeypatch.setattr(_settings, "STT_PARTIALS_ENABLED", False)

    called = {"fetch": False, "transcribe": False}

    def fake_fetch(key):
        called["fetch"] = True
        return b""

    def fake_transcribe(data, language=None):
        called["transcribe"] = True
        return ("x", None, None, None)

    monkeypatch.setattr(_mod, "_fetch_chunk_bytes", fake_fetch)
    monkeypatch.setattr(_mod, "_transcribe_bytes", fake_transcribe)

    mock_producer = AsyncMock()

    class FakeDB:
        async def __aenter__(self): return self
        async def __aexit__(self, *a): return False

    with patch("app.shared.db.session.AsyncSessionLocal", return_value=FakeDB()), \
         patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        result = await _handle_chunk_message({
            "session_id": SESSION_ID,
            "chunk_id": CHUNK_ID,
            "sequence": SEQUENCE,
            "minio_key": MINIO_KEY,
            "user_id": "user-1",
        })

    assert result == "ok"
    assert called["fetch"] is False
    assert called["transcribe"] is False
    mock_producer.send_and_wait.assert_not_awaited()
