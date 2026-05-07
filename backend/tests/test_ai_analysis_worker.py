"""Unit tests for the AI analysis Celery worker (projects-xfla).

Tests run without real Kafka, Anthropic SDK, or Celery installed locally —
all external deps are stubbed at import time via sys.modules injection
(same pattern as test_stt_worker.py).

Covers:
- _call_claude: returns parsed JSON on valid response
- _call_claude: falls back to empty lists on non-JSON response
- _analyze_transcript: happy path — publishes to ai.task.commands
- _analyze_transcript: empty ANTHROPIC_API_KEY → publishes empty tasks/reports
- _analyze_transcript: Claude API error → publishes empty tasks/reports
- _analyze_transcript: empty text in message → skips publish (via consumer guard)
- Consumer loop skips messages with empty text
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import types
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Stub heavy deps before loading ai_analysis_worker
# ---------------------------------------------------------------------------

def _ensure_package(name: str):
    if name not in sys.modules:
        mod = types.ModuleType(name)
        mod.__path__ = []
        sys.modules[name] = mod


def _inject_stubs():
    # celery stub
    celery_mod = types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn) if not a else a[0]
    sys.modules.setdefault("celery", celery_mod)

    # aiokafka stub
    aio_mod = types.ModuleType("aiokafka")
    aio_mod.AIOKafkaConsumer = MagicMock
    sys.modules.setdefault("aiokafka", aio_mod)

    # anthropic stub — minimal: Anthropic client with messages.create
    anthropic_mod = types.ModuleType("anthropic")

    class _FakeContent:
        def __init__(self, text):
            self.text = text

    class _FakeMessage:
        def __init__(self, text):
            self.content = [_FakeContent(text)]

    class _FakeMessages:
        def __init__(self, text):
            self._text = text

        def create(self, **kwargs):
            return _FakeMessage(self._text)

    class _FakeAnthropic:
        def __init__(self, api_key=None):
            self.messages = _FakeMessages(
                json.dumps({
                    "tasks": [{"title": "Test task", "assignee_role": "IT", "deadline": "2026-05-10", "priority": "high", "description": None}],
                    "reports": [{"type": "progress", "department": "Finance", "summary": "Monthly summary"}],
                })
            )

    anthropic_mod.Anthropic = _FakeAnthropic
    sys.modules.setdefault("anthropic", anthropic_mod)

    # app.shared.kafka.producer stub
    _ensure_package("app")
    _ensure_package("app.shared")
    _ensure_package("app.shared.kafka")
    producer_mod = types.ModuleType("app.shared.kafka.producer")
    producer_mod.get_producer = AsyncMock()

    class _Topics:
        AUDIO_TRANSCRIPTS_FINAL = "audio.transcripts.final"
        AI_TASK_COMMANDS = "ai.task.commands"

    producer_mod.Topics = _Topics
    sys.modules.setdefault("app.shared.kafka.producer", producer_mod)

    # app.shared.core.config stub
    _ensure_package("app.shared.core")
    config_mod = types.ModuleType("app.shared.core.config")

    class _Settings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"

    config_mod.settings = _Settings()
    sys.modules.setdefault("app.shared.core.config", config_mod)


_inject_stubs()

# ---------------------------------------------------------------------------
# Load ai_analysis_worker module directly
# ---------------------------------------------------------------------------

import pathlib

_worker_path = (
    pathlib.Path(__file__).parent.parent
    / "app" / "celery" / "tasks" / "ai_analysis_worker.py"
)
_spec = importlib.util.spec_from_file_location("ai_analysis_worker_isolated", _worker_path)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

_call_claude = _mod._call_claude
_analyze_transcript = _mod._analyze_transcript


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SESSION_ID = str(uuid.uuid4())
TRANSCRIPT_ID = str(uuid.uuid4())
TRANSCRIPT_TEXT = (
    "Bugun kengashda IT bo'limi boshlig'i hisobot tayyorlashi kerak bo'ldi. "
    "Moliya bo'limi oylik hisob-kitobni 10-maygacha topshirishi lozim."
)


# ---------------------------------------------------------------------------
# _call_claude
# ---------------------------------------------------------------------------

def test_call_claude_returns_parsed_json(monkeypatch):
    expected = {
        "tasks": [{"title": "Hisobot tayyorlash", "assignee_role": "IT", "deadline": "2026-05-10", "priority": "high", "description": None}],
        "reports": [],
    }

    import anthropic as _anthropic_mod

    class _GoodAnthropic:
        def __init__(self, api_key=None):
            class _Msgs:
                def create(self_, **kwargs):
                    class _Msg:
                        content = [SimpleNamespace(text=json.dumps(expected))]
                    return _Msg()
            self.messages = _Msgs()

    monkeypatch.setattr(_anthropic_mod, "Anthropic", _GoodAnthropic)

    result, raw = _call_claude(TRANSCRIPT_TEXT, "claude-3-5-haiku-20241022", "key")
    assert result["tasks"][0]["title"] == "Hisobot tayyorlash"
    assert result["reports"] == []


def test_call_claude_falls_back_on_bad_json(monkeypatch):
    import anthropic as _anthropic_mod

    class _BadAnthropic:
        def __init__(self, api_key=None):
            class _Msgs:
                def create(self_, **kwargs):
                    class _Msg:
                        content = [SimpleNamespace(text="Here are your tasks: not JSON")]
                    return _Msg()
            self.messages = _Msgs()

    monkeypatch.setattr(_anthropic_mod, "Anthropic", _BadAnthropic)

    result, raw = _call_claude(TRANSCRIPT_TEXT, "claude-3-5-haiku-20241022", "key")
    assert result == {"tasks": [], "reports": []}


# ---------------------------------------------------------------------------
# _analyze_transcript — happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_happy_path(monkeypatch):
    structured = {
        "tasks": [{"title": "Task 1", "assignee_role": "HR", "deadline": "2026-05-15", "priority": "medium", "description": None}],
        "reports": [{"type": "weekly", "department": "IT", "summary": "IT weekly report"}],
    }

    def fake_call_claude(text, model, api_key):
        return structured, json.dumps(structured)

    monkeypatch.setattr(_mod, "_call_claude", fake_call_claude)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-1")

    mock_producer.send_and_wait.assert_awaited_once()
    topic = mock_producer.send_and_wait.call_args[0][0]
    assert topic == "ai.task.commands"
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["session_id"] == SESSION_ID
    assert payload["transcript_id"] == TRANSCRIPT_ID
    assert payload["user_id"] == "user-1"
    assert len(payload["tasks"]) == 1
    assert len(payload["reports"]) == 1
    assert payload["tasks"][0]["title"] == "Task 1"


# ---------------------------------------------------------------------------
# _analyze_transcript — no API key → empty analysis still published
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_no_api_key_publishes_empty(monkeypatch):
    import app.shared.core.config as _config_mod

    class _NoKeySettings:
        ANTHROPIC_API_KEY = ""
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"

    monkeypatch.setattr(_config_mod, "settings", _NoKeySettings())

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-2")

    mock_producer.send_and_wait.assert_awaited_once()
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["tasks"] == []
    assert payload["reports"] == []


# ---------------------------------------------------------------------------
# _analyze_transcript — Claude API error → empty analysis still published
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_api_error_still_publishes(monkeypatch):
    def boom(text, model, api_key):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(_mod, "_call_claude", boom)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-3")

    mock_producer.send_and_wait.assert_awaited_once()
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["tasks"] == []
    assert payload["reports"] == []


# ---------------------------------------------------------------------------
# _analyze_transcript — Kafka publish failure → no raise
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_kafka_failure_no_raise(monkeypatch):
    structured = {"tasks": [], "reports": []}

    def fake_call_claude(text, model, api_key):
        return structured, ""

    monkeypatch.setattr(_mod, "_call_claude", fake_call_claude)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock(side_effect=Exception("Kafka down"))

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        # Must not raise
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-4")


# ---------------------------------------------------------------------------
# Consumer loop skips empty-text messages
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_consumer_skips_empty_text_messages(monkeypatch):
    """_consume_transcripts_loop skips messages where text is blank."""
    called = []

    async def fake_analyze(session_id, transcript_id, text, user_id):
        called.append(text)

    monkeypatch.setattr(_mod, "_analyze_transcript", fake_analyze)

    # Build two fake messages: one empty, one valid
    empty_msg = SimpleNamespace(value={"session_id": SESSION_ID, "transcript_id": TRANSCRIPT_ID, "text": "", "user_id": "u1"})
    valid_msg = SimpleNamespace(value={"session_id": SESSION_ID, "transcript_id": TRANSCRIPT_ID, "text": TRANSCRIPT_TEXT, "user_id": "u1"})

    # Fake consumer that yields 2 messages then stops
    class FakeConsumer:
        def __init__(self, *args, **kwargs):
            pass

        async def start(self):
            pass

        async def stop(self):
            pass

        def __aiter__(self):
            return self._gen()

        async def _gen(self):
            yield empty_msg
            yield valid_msg

    import aiokafka as _aiokafka
    monkeypatch.setattr(_aiokafka, "AIOKafkaConsumer", FakeConsumer)

    # Run the consumer loop (it won't block forever because FakeConsumer exhausts)
    await _mod._consume_transcripts_loop()

    # Only the valid message should have triggered analysis
    assert called == [TRANSCRIPT_TEXT]
