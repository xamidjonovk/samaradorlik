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
  "flags": [
    {
      "type": "urgent" | "blocked" | "conflict",
      "summary": str,
      "segment_start_ms": int | null,
      "segment_end_ms": int | null
    }
  ],
  "action_density": float | null,   # 0.0–1.0 task density score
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
You are a government task extraction and meeting analysis assistant. \
Given a meeting transcript, extract all actionable tasks, report requests, \
and sentiment/urgency signals. \
Respond ONLY with a valid JSON object — no markdown, no commentary. \
The JSON must conform to this schema:
{
  "tasks": [
    {
      "title": "<short imperative title>",
      "assignee_name": "<speaker name or null>",
      "assignee_role": "<role or department, or null>",
      "deadline": "<ISO date YYYY-MM-DD or relative like '3 days', or null>",
      "priority": "<low|medium|high>",
      "description": "<extra context, or null>",
      "segment_start_ms": <integer ms or null>,
      "segment_end_ms": <integer ms or null>,
      "source_utterance_indices": [<int>, ...]
    }
  ],
  "reports": [
    {
      "type": "<report type>",
      "department": "<department name, or null>",
      "summary": "<what the report should cover>"
    }
  ],
  "flags": [
    {
      "type": "<urgent|blocked|conflict>",
      "summary": "<one-sentence description of the moment>",
      "segment_start_ms": <integer ms or null>,
      "segment_end_ms": <integer ms or null>
    }
  ],
  "action_density": <float 0.0 to 1.0>
}
Flag type definitions:
  urgent   — deadlines, emergencies, or high-stakes decisions explicitly mentioned
  blocked  — problems, blockers, or obstacles preventing progress
  conflict — disagreement or tension between participants
action_density: fraction of the meeting (0.0–1.0) that contains task-generating discussion.
  0.0 = purely informational, 1.0 = every utterance has actionable content.
When utterances with timestamps are provided, use start_ms/end_ms of the
FIRST and LAST utterance that mention each task or flag.
If there are no tasks, return an empty list. Same for reports and flags.
"""

_USER_TEMPLATE_TEXT = "Meeting transcript:\n\n{transcript}"

_USER_TEMPLATE_UTTERANCES = """\
Meeting transcript (structured utterances with timestamps):

{utterances_json}

Each utterance has a speaker_id (e.g. "Speaker 1") and optionally a speaker_name \
when the participant was identified. Use start_ms/end_ms from the relevant utterances \
to populate segment_start_ms and segment_end_ms. \
When a task is clearly directed at a named person, copy their speaker_name \
(or the name explicitly spoken in the transcript) verbatim into assignee_name. \
This name will be matched against the user database — use the exact full name when known.
"""


# ---------------------------------------------------------------------------
# Provider: Claude (Anthropic SDK)
# ---------------------------------------------------------------------------

def _call_claude(transcript: str, model: str, api_key: str) -> tuple[dict[str, Any], str]:
    """Legacy: call Claude with plain text. Use _call_claude_msg for direct user_msg."""
    return _call_claude_msg(_USER_TEMPLATE_TEXT.format(transcript=transcript), model, api_key)


def _call_claude_msg(user_msg: str, model: str, api_key: str) -> tuple[dict[str, Any], str]:
    """Call Claude API synchronously and return (parsed_dict, raw_text)."""
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)
    message = client.messages.create(
        model=model,
        max_tokens=4096,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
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
# Provider: Gemini (google-genai SDK)
# ---------------------------------------------------------------------------

def _call_gemini_msg(user_msg: str, model: str, api_key: str) -> tuple[dict[str, Any], str]:
    """Call Gemini API synchronously and return (parsed_dict, raw_text).

    Uses the same google-genai client pattern as the STT worker.
    Falls back to {"tasks": [], "reports": []} on any error.
    """
    from google import genai as google_genai  # type: ignore[import]
    from google.genai import types as gtypes  # type: ignore[import]

    client = google_genai.Client(api_key=api_key)

    # Gemini requires the system prompt to be passed as system_instruction
    response = client.models.generate_content(
        model=model,
        contents=user_msg,
        config=gtypes.GenerateContentConfig(
            system_instruction=_SYSTEM_PROMPT,
            response_mime_type="application/json",
            max_output_tokens=4096,
            temperature=0.2,
        ),
    )
    raw_text = (response.text or "").strip()
    logger.debug("Gemini AI raw response (first 400 chars): %r", raw_text[:400])

    if hasattr(response, "usage_metadata") and response.usage_metadata:
        um = response.usage_metadata
        logger.info(
            "Gemini AI analysis usage: prompt_tokens=%s output_tokens=%s total=%s",
            getattr(um, "prompt_token_count", "?"),
            getattr(um, "candidates_token_count", "?"),
            getattr(um, "total_token_count", "?"),
        )

    try:
        result = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        logger.error("Gemini returned non-JSON response: %s — %r", exc, raw_text[:200])
        result = {"tasks": [], "reports": []}

    return result, raw_text


# ---------------------------------------------------------------------------
# Provider: llama-server (OpenAI-compatible HTTP)
# ---------------------------------------------------------------------------

async def _call_llama(transcript: str, server_url: str) -> tuple[dict[str, Any], str]:
    """Legacy: call llama with plain text. Use _call_llama_msg for direct user_msg."""
    return await _call_llama_msg(_USER_TEMPLATE_TEXT.format(transcript=transcript), server_url)


async def _call_llama_msg(
    user_msg: str,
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
            {"role": "user", "content": user_msg},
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
    utterances: list | None = None,
) -> None:
    """Run AI analysis on a transcript and publish to ai.task.commands.

    When utterances (Gemini batch output) are provided, uses the structured
    utterance prompt so the LLM can anchor tasks to segment_start/end_ms.
    """
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings

    provider = (settings.LLM_PROVIDER or "claude").lower()

    # Build user message — prefer utterances for richer task anchoring
    if utterances:
        utterances_json = json.dumps(utterances, ensure_ascii=False, indent=2)
        user_msg = _USER_TEMPLATE_UTTERANCES.format(utterances_json=utterances_json)
    else:
        user_msg = _USER_TEMPLATE_TEXT.format(transcript=text)

    structured: dict[str, Any]
    raw_text: str

    if provider == "local":
        logger.info(
            "Calling llama-server for session=%s transcript=%s text_len=%d server=%s",
            session_id, transcript_id, len(text), settings.LLAMA_SERVER_URL,
        )
        try:
            structured, raw_text = await _call_llama_msg(user_msg, settings.LLAMA_SERVER_URL)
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
                    _call_claude_msg, user_msg, settings.AI_MODEL, settings.ANTHROPIC_API_KEY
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

    elif provider == "gemini":
        gemini_api_key = settings.GEMINI_API_KEY
        if not gemini_api_key:
            logger.warning(
                "GEMINI_API_KEY not set — publishing empty analysis for session=%s",
                session_id,
            )
            structured = {"tasks": [], "reports": []}
            raw_text = ""
        else:
            gemini_model = getattr(settings, "AI_GEMINI_MODEL", None) or "gemini-2.0-flash"
            logger.info(
                "Calling Gemini API for session=%s transcript=%s text_len=%d model=%s",
                session_id, transcript_id, len(text), gemini_model,
            )
            try:
                structured, raw_text = await asyncio.to_thread(
                    _call_gemini_msg, user_msg, gemini_model, gemini_api_key
                )
                logger.info(
                    "Gemini analysis done session=%s tasks=%d reports=%d",
                    session_id,
                    len(structured.get("tasks", [])),
                    len(structured.get("reports", [])),
                )
            except Exception as exc:
                logger.error(
                    "Gemini API call failed session=%s: %s", session_id, exc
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

    # Validate action_density is a float in [0, 1]
    raw_density = structured.get("action_density")
    try:
        action_density: float | None = float(raw_density) if raw_density is not None else None
        if action_density is not None:
            action_density = max(0.0, min(1.0, action_density))
    except (TypeError, ValueError):
        action_density = None

    payload = {
        "session_id": session_id,
        "transcript_id": transcript_id,
        "user_id": user_id,
        "tasks": structured.get("tasks", []),
        "reports": structured.get("reports", []),
        "flags": structured.get("flags", []),
        "action_density": action_density,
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
                # Gemini batch flow: utterances list in payload (projects-f21u)
                utterances: list | None = value.get("utterances") or None

                if not text and not utterances:
                    logger.warning(
                        "Empty transcript in audio.transcripts.final session=%s — skipping",
                        session_id,
                    )
                    continue

                logger.info(
                    "Received final transcript session=%s text_len=%d utterances=%s",
                    session_id, len(text), len(utterances) if utterances else 0,
                )
                await _analyze_transcript(
                    session_id, transcript_id, text, user_id, utterances=utterances
                )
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
