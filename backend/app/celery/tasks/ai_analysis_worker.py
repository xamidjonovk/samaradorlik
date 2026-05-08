"""AI analysis Celery worker — transcript to structured task data.

Consumption model
-----------------
One long-running consumer loop:

  ai_analysis_consumer()
    Consumes audio.transcripts.final
    For each message:
      1. Extract full transcript text
      2. Build structured prompt for the configured LLM provider
      3. Call LLM → extract JSON { tasks, reports }
      4. Publish structured result to ai.task.commands topic

LLM providers
-------------
Controlled by the LLM_PROVIDER env var (default "claude"):

  LLM_PROVIDER=claude   → Anthropic API via anthropic SDK (original behaviour)
  LLM_PROVIDER=local    → llama-server OpenAI-compatible /v1/chat/completions
                          via httpx.  Model stays resident — no reload per task.

For local inference, run llama-server (see docker-compose.yml llama-server
service, or scripts/download_model.sh + docs/ note).  When the server is
unreachable the worker logs an error and publishes an empty result — it never
crashes the consumer loop.

Output schema published to ai.task.commands
-------------------------------------------
{
  "session_id": str,
  "transcript_id": str,
  "user_id": str,
  "tasks": [
    {
      "title": str,
      "assignee_role": str | null,
      "deadline": str | null,   # ISO 8601 date or relative e.g. "3 days"
      "priority": "low" | "medium" | "high",
      "description": str | null
    }
  ],
  "reports": [
    {
      "type": str,
      "department": str | null,
      "summary": str
    }
  ],
  "raw_json": str   # full LLM response text for audit
}

Design notes
------------
- _call_claude  — sync Anthropic SDK call (wrapped in asyncio.to_thread)
- _call_llama   — async httpx POST to llama-server /v1/chat/completions
- Both functions return (parsed_dict, raw_text).
- Falls back to empty tasks/reports list if JSON parse fails; still publishes.
- Consumer runs as a standalone async script (scripts/run_ai_analysis_worker.py),
  same pattern as the STT worker.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

from celery import shared_task

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """\
You are a government task extraction assistant. Given a meeting transcript, \
extract all actionable tasks and any report requests mentioned. \
Respond ONLY with a valid JSON object — no markdown, no commentary. \
The JSON must conform to this schema:
{
  "tasks": [
    {
      "title": "<short imperative title>",
      "assignee_role": "<role or department, or null>",
      "deadline": "<ISO date YYYY-MM-DD or relative like '3 days', or null>",
      "priority": "<low|medium|high>",
      "description": "<extra context, or null>"
    }
  ],
  "reports": [
    {
      "type": "<report type>",
      "department": "<department name, or null>",
      "summary": "<what the report should cover>"
    }
  ]
}
If there are no tasks, return an empty list. Same for reports.
"""

_USER_TEMPLATE = "Meeting transcript:\n\n{transcript}"


# ---------------------------------------------------------------------------
# Provider: Claude (Anthropic SDK)
# ---------------------------------------------------------------------------

def _call_claude(transcript: str, model: str, api_key: str) -> tuple[dict[str, Any], str]:
    """Call Claude API synchronously and return (parsed_dict, raw_text)."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=2048,
        system=_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": _USER_TEMPLATE.format(transcript=transcript),
            }
        ],
    )
    raw_text = message.content[0].text.strip()
    logger.debug("Claude raw response (first 400 chars): %r", raw_text[:400])

    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.error("Claude returned non-JSON response: %s — %r", exc, raw_text[:200])
        result = {"tasks": [], "reports": []}

    return result, raw_text


# ---------------------------------------------------------------------------
# Provider: llama-server (OpenAI-compatible HTTP)
# ---------------------------------------------------------------------------

async def _call_llama(
    transcript: str,
    server_url: str,
) -> tuple[dict[str, Any], str]:
    """POST to llama-server /v1/chat/completions and return (parsed_dict, raw_text).

    Uses response_format={"type": "json_object"} to request JSON-only output.
    Falls back to {"tasks": [], "reports": []} on any error (server down, timeout,
    JSON parse failure) so the consumer loop never crashes.
    """
    import httpx

    endpoint = f"{server_url.rstrip('/')}/v1/chat/completions"
    payload = {
        "model": "local",  # llama-server ignores model name but requires the field
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _USER_TEMPLATE.format(transcript=transcript)},
        ],
        "max_tokens": 2048,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }

    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(endpoint, json=payload)
            resp.raise_for_status()
    except httpx.ConnectError as exc:
        logger.error("llama-server unreachable at %s: %s", endpoint, exc)
        return {"tasks": [], "reports": []}, ""
    except httpx.HTTPStatusError as exc:
        logger.error("llama-server HTTP error %s: %s", exc.response.status_code, exc)
        return {"tasks": [], "reports": []}, ""
    except Exception as exc:
        logger.error("llama-server request failed: %s", exc)
        return {"tasks": [], "reports": []}, ""

    elapsed = time.monotonic() - t0
    data = resp.json()

    # Extract token usage for latency logging
    usage = data.get("usage", {})
    completion_tokens = usage.get("completion_tokens", 0)
    tok_per_s = completion_tokens / elapsed if elapsed > 0 else 0
    logger.info(
        "llama-server response: %.2fs  completion_tokens=%d  tok/s=%.1f",
        elapsed,
        completion_tokens,
        tok_per_s,
    )

    try:
        raw_text = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError) as exc:
        logger.error("Unexpected llama-server response shape: %s — %r", exc, data)
        return {"tasks": [], "reports": []}, ""

    logger.debug("llama-server raw response (first 400 chars): %r", raw_text[:400])

    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.error(
            "llama-server returned non-JSON content: %s — %r", exc, raw_text[:200]
        )
        result = {"tasks": [], "reports": []}

    return result, raw_text


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

async def _analyze_transcript(
    session_id: str,
    transcript_id: str,
    text: str,
    user_id: str,
) -> None:
    """Run AI analysis on a transcript and publish to ai.task.commands."""
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings

    provider = (settings.LLM_PROVIDER or "claude").lower()

    structured: dict[str, Any]
    raw_text: str

    if provider == "local":
        logger.info(
            "Calling llama-server for session=%s transcript=%s text_len=%d server=%s",
            session_id, transcript_id, len(text), settings.LLAMA_SERVER_URL,
        )
        try:
            structured, raw_text = await _call_llama(text, settings.LLAMA_SERVER_URL)
            logger.info(
                "Local LLM analysis done session=%s tasks=%d reports=%d",
                session_id,
                len(structured.get("tasks", [])),
                len(structured.get("reports", [])),
            )
        except Exception as exc:
            logger.error(
                "Local LLM call failed session=%s: %s", session_id, exc
            )
            structured = {"tasks": [], "reports": []}
            raw_text = ""

    elif provider == "claude":
        if not settings.ANTHROPIC_API_KEY:
            logger.warning(
                "ANTHROPIC_API_KEY not set — publishing empty analysis for session=%s",
                session_id,
            )
            structured = {"tasks": [], "reports": []}
            raw_text = ""
        else:
            logger.info(
                "Calling Claude API for session=%s transcript=%s text_len=%d",
                session_id, transcript_id, len(text),
            )
            try:
                structured, raw_text = await asyncio.to_thread(
                    _call_claude, text, settings.AI_MODEL, settings.ANTHROPIC_API_KEY
                )
                logger.info(
                    "Claude analysis done session=%s tasks=%d reports=%d",
                    session_id,
                    len(structured.get("tasks", [])),
                    len(structured.get("reports", [])),
                )
            except Exception as exc:
                logger.error(
                    "Claude API call failed session=%s: %s", session_id, exc
                )
                structured = {"tasks": [], "reports": []}
                raw_text = ""
    else:
        logger.error(
            "Unknown LLM_PROVIDER=%r for session=%s — publishing empty result",
            provider, session_id,
        )
        structured = {"tasks": [], "reports": []}
        raw_text = ""

    payload = {
        "session_id": session_id,
        "transcript_id": transcript_id,
        "user_id": user_id,
        "tasks": structured.get("tasks", []),
        "reports": structured.get("reports", []),
        "raw_json": raw_text,
    }

    try:
        producer = await get_producer()
        await producer.send_and_wait(
            Topics.AI_TASK_COMMANDS,
            value=payload,
            key=session_id,
        )
        logger.info(
            "Published to ai.task.commands session=%s tasks=%d reports=%d",
            session_id,
            len(payload["tasks"]),
            len(payload["reports"]),
        )
    except Exception as exc:
        logger.error(
            "Kafka publish to ai.task.commands failed session=%s: %s",
            session_id, exc,
        )


# ---------------------------------------------------------------------------
# Consumer loop
# ---------------------------------------------------------------------------

async def _consume_transcripts_loop() -> None:
    """Blocking Kafka consumer loop for audio.transcripts.final."""
    from aiokafka import AIOKafkaConsumer
    from app.shared.core.config import settings

    consumer = AIOKafkaConsumer(
        "audio.transcripts.final",
        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
        group_id="ai-analysis-worker",
        value_deserializer=lambda raw: json.loads(raw.decode("utf-8")),
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    logger.info("AI analysis consumer started — listening on audio.transcripts.final")
    try:
        async for msg in consumer:
            try:
                value = msg.value
                session_id: str = value.get("session_id", "")
                transcript_id: str = value.get("transcript_id", "")
                text: str = value.get("text", "")
                user_id: str = value.get("user_id", "")

                if not text:
                    logger.warning(
                        "Empty transcript in audio.transcripts.final session=%s — skipping",
                        session_id,
                    )
                    continue

                logger.info(
                    "Received final transcript session=%s text_len=%d",
                    session_id, len(text),
                )
                await _analyze_transcript(session_id, transcript_id, text, user_id)
            except Exception as exc:
                logger.exception("Unhandled error in AI analysis handler: %s", exc)
    finally:
        await consumer.stop()
        logger.info("AI analysis consumer stopped")


def _run(coro):
    """Run a coroutine in a fresh event loop (Celery task context)."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# Celery task entrypoint
# ---------------------------------------------------------------------------

@shared_task(
    name="app.celery.tasks.ai_analysis_worker.ai_analysis_consumer",
    bind=True,
    max_retries=0,     # Long-running loop — never auto-retry
    acks_late=False,
)
def ai_analysis_consumer(self):
    """Long-running Celery task: Kafka consumer for audio.transcripts.final → ai.task.commands."""
    logger.info("Starting AI analysis consumer task")
    _run(_consume_transcripts_loop())
