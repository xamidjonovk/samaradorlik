"""Unit tests for the AI analysis Celery worker.

Tests run without real Kafka, Anthropic SDK, httpx, or Celery installed locally —
all external deps are stubbed at import time via sys.modules injection
(same pattern as test_stt_worker.py).

Covers:
- _call_claude: returns parsed JSON on valid response
- _call_claude: falls back to empty lists on non-JSON response
- _call_llama: happy path — parses OpenAI-compatible response
- _call_llama: server unreachable (httpx.ConnectError) → empty result, no raise
- _call_llama: HTTP error status → empty result, no raise
- _call_llama: non-JSON content → empty result, no raise
- _analyze_transcript: LLM_PROVIDER=claude happy path
- _analyze_transcript: LLM_PROVIDER=local happy path (mocked httpx)
- _analyze_transcript: empty ANTHROPIC_API_KEY → publishes empty tasks/reports
- _analyze_transcript: LLM API error → publishes empty tasks/reports
- _analyze_transcript: unknown LLM_PROVIDER → publishes empty tasks/reports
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

from tests._stub_isolation import StubRecorder

_stubs = StubRecorder()


# ---------------------------------------------------------------------------
# Stub heavy deps before loading ai_analysis_worker
# ---------------------------------------------------------------------------

def _ensure_package(name: str):
    _stubs.ensure_package(name)


def _inject_stubs():
    # celery stub
    celery_mod = types.ModuleType("celery")
    celery_mod.shared_task = lambda *a, **kw: (lambda fn: fn) if not a else a[0]
    _stubs.set("celery", celery_mod)

    # aiokafka stub
    aio_mod = types.ModuleType("aiokafka")
    aio_mod.AIOKafkaConsumer = MagicMock
    _stubs.set("aiokafka", aio_mod)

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
    _stubs.set("anthropic", anthropic_mod)

    # httpx stub — AsyncClient that can be monkey-patched per test
    httpx_mod = types.ModuleType("httpx")

    class _FakeResponse:
        def __init__(self, data):
            self._data = data
            self.status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return self._data

    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json=None):
            return _FakeResponse({
                "choices": [{"message": {"content": '{"tasks":[],"reports":[]}'}}],
                "usage": {"completion_tokens": 50},
            })

    httpx_mod.AsyncClient = _FakeAsyncClient
    httpx_mod.ConnectError = type("ConnectError", (Exception,), {})
    httpx_mod.HTTPStatusError = type("HTTPStatusError", (Exception,), {"response": SimpleNamespace(status_code=500)})
    _stubs.set("httpx", httpx_mod)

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
    _stubs.set("app.shared.kafka.producer", producer_mod)

    # app.shared.core.config stub
    _ensure_package("app.shared.core")
    config_mod = types.ModuleType("app.shared.core.config")

    class _Settings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "claude"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/Qwen2.5-7B-Instruct-Q4_K_M.gguf"

    config_mod.settings = _Settings()
    _stubs.set("app.shared.core.config", config_mod)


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
try:
    _spec.loader.exec_module(_mod)
finally:
    _stubs.restore()


@pytest.fixture(autouse=True)
def _stub_modules():
    _stubs.reinstall()
    try:
        yield
    finally:
        _stubs.restore()


_call_claude = _mod._call_claude
_call_llama = _mod._call_llama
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
# _call_llama
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_call_llama_happy_path(monkeypatch):
    """_call_llama parses a well-formed OpenAI-compatible response."""
    import json as json_module
    import httpx as _httpx_mod

    expected = {
        "tasks": [{"title": "Llama task", "assignee_role": "HR", "deadline": None, "priority": "low", "description": None}],
        "reports": [],
    }

    class _GoodClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json=None):
            class _Resp:
                status_code = 200

                def raise_for_status(self_):
                    pass

                def json(self_):
                    return {
                        "choices": [{"message": {"content": json_module.dumps(expected)}}],
                        "usage": {"completion_tokens": 30},
                    }
            return _Resp()

    monkeypatch.setattr(_httpx_mod, "AsyncClient", _GoodClient)

    result, raw = await _call_llama(TRANSCRIPT_TEXT, "http://localhost:8080")
    assert result["tasks"][0]["title"] == "Llama task"
    assert result["reports"] == []


@pytest.mark.asyncio
async def test_call_llama_connect_error_returns_empty(monkeypatch):
    """_call_llama returns empty result when server is unreachable."""
    import httpx as _httpx_mod

    class _FailClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json=None):
            raise _httpx_mod.ConnectError("refused")

    monkeypatch.setattr(_httpx_mod, "AsyncClient", _FailClient)

    result, raw = await _call_llama(TRANSCRIPT_TEXT, "http://localhost:8080")
    assert result == {"tasks": [], "reports": []}
    assert raw == ""


@pytest.mark.asyncio
async def test_call_llama_non_json_returns_empty(monkeypatch):
    """_call_llama returns empty result when server returns non-JSON content."""
    import httpx as _httpx_mod

    class _BadContentClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, url, json=None):
            class _Resp:
                status_code = 200

                def raise_for_status(self_):
                    pass

                def json(self_):
                    return {
                        "choices": [{"message": {"content": "Sure, here are the tasks: not JSON"}}],
                        "usage": {"completion_tokens": 10},
                    }
            return _Resp()

    monkeypatch.setattr(_httpx_mod, "AsyncClient", _BadContentClient)

    result, raw = await _call_llama(TRANSCRIPT_TEXT, "http://localhost:8080")
    assert result == {"tasks": [], "reports": []}


# ---------------------------------------------------------------------------
# _analyze_transcript — LLM_PROVIDER=claude happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_claude_happy_path(monkeypatch):
    structured = {
        "tasks": [{"title": "Task 1", "assignee_role": "HR", "deadline": "2026-05-15", "priority": "medium", "description": None}],
        "reports": [{"type": "weekly", "department": "IT", "summary": "IT weekly report"}],
    }

    def fake_call_claude(text, model, api_key):
        return structured, json.dumps(structured)

    monkeypatch.setattr(_mod, "_call_claude", fake_call_claude)
    # _analyze_transcript now uses _call_claude_msg internally (projects-f21u)
    monkeypatch.setattr(_mod, "_call_claude_msg", fake_call_claude)

    import app.shared.core.config as _config_mod

    class _ClaudeSettings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "claude"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/test.gguf"

    monkeypatch.setattr(_config_mod, "settings", _ClaudeSettings())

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
    assert payload["tasks"][0]["title"] == "Task 1"
    assert len(payload["reports"]) == 1


# ---------------------------------------------------------------------------
# _analyze_transcript — LLM_PROVIDER=local happy path
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_local_happy_path(monkeypatch):
    """LLM_PROVIDER=local routes to _call_llama and publishes correctly."""
    structured = {
        "tasks": [{"title": "Local task", "assignee_role": "Finance", "deadline": "2026-05-20", "priority": "high", "description": None}],
        "reports": [],
    }

    async def fake_call_llama(text, server_url):
        return structured, json.dumps(structured)

    monkeypatch.setattr(_mod, "_call_llama", fake_call_llama)
    # _analyze_transcript now uses _call_llama_msg internally (projects-f21u)
    monkeypatch.setattr(_mod, "_call_llama_msg", fake_call_llama)

    import app.shared.core.config as _config_mod

    class _LocalSettings:
        ANTHROPIC_API_KEY = ""
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "local"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/Qwen2.5-7B-Instruct-Q4_K_M.gguf"

    monkeypatch.setattr(_config_mod, "settings", _LocalSettings())

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-local")

    mock_producer.send_and_wait.assert_awaited_once()
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["user_id"] == "user-local"
    assert payload["tasks"][0]["title"] == "Local task"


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
        LLM_PROVIDER = "claude"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/test.gguf"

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
# _analyze_transcript — LLM API error → empty analysis still published
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_api_error_still_publishes(monkeypatch):
    import app.shared.core.config as _config_mod

    class _ClaudeSettings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "claude"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/test.gguf"

    monkeypatch.setattr(_config_mod, "settings", _ClaudeSettings())

    def boom(text, model, api_key):
        raise RuntimeError("connection refused")

    monkeypatch.setattr(_mod, "_call_claude", boom)
    monkeypatch.setattr(_mod, "_call_claude_msg", boom)

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-3")

    mock_producer.send_and_wait.assert_awaited_once()
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["tasks"] == []
    assert payload["reports"] == []


# ---------------------------------------------------------------------------
# _analyze_transcript — unknown LLM_PROVIDER → empty result published
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_unknown_provider_publishes_empty(monkeypatch):
    import app.shared.core.config as _config_mod

    class _UnknownSettings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "openai"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/test.gguf"

    monkeypatch.setattr(_config_mod, "settings", _UnknownSettings())

    mock_producer = AsyncMock()
    mock_producer.send_and_wait = AsyncMock()

    with patch("app.shared.kafka.producer.get_producer", return_value=mock_producer):
        await _analyze_transcript(SESSION_ID, TRANSCRIPT_ID, TRANSCRIPT_TEXT, "user-5")

    mock_producer.send_and_wait.assert_awaited_once()
    payload = mock_producer.send_and_wait.call_args[1]["value"]
    assert payload["tasks"] == []
    assert payload["reports"] == []


# ---------------------------------------------------------------------------
# _analyze_transcript — Kafka publish failure → no raise
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_transcript_kafka_failure_no_raise(monkeypatch):
    import app.shared.core.config as _config_mod

    class _ClaudeSettings:
        ANTHROPIC_API_KEY = "test-key"
        AI_MODEL = "claude-3-5-haiku-20241022"
        KAFKA_BOOTSTRAP_SERVERS = "localhost:9092"
        LLM_PROVIDER = "claude"
        LLAMA_SERVER_URL = "http://localhost:8080"
        LLAMA_NGL = 28
        LLAMA_MODEL_PATH = "/models/test.gguf"

    monkeypatch.setattr(_config_mod, "settings", _ClaudeSettings())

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

    async def fake_analyze(session_id, transcript_id, text, user_id, utterances=None):
        called.append(text)

    monkeypatch.setattr(_mod, "_analyze_transcript", fake_analyze)

    # Build two fake messages: one empty (no text, no utterances), one valid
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
