"""AI analysis Celery worker — transcript to structured task data.

Consumption model
-----------------
One long-running consumer loop:

  ai_analysis_consumer()
    Consumes audio.transcripts.final
    For each message:
      1. Extract full transcript text
      2. Build structured prompt for Claude API
      3. Call Anthropic API → extract JSON { tasks, reports }
      4. Publish structured result to ai.task.commands topic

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
  "raw_json": str   # full Claude response text for audit
}

Design notes
------------
- Uses anthropic SDK (sync inside asyncio.to_thread) to avoid blocking the loop.
- Prompt instructs Claude to respond ONLY with valid JSON — no markdown fences.
- Falls back to empty tasks/reports list if JSON parse fails; still publishes.
- Consumer runs as a standalone async script (scripts/run_ai_analysis_worker.py),
  same pattern as the STT worker.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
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
# AI extraction
# ---------------------------------------------------------------------------

def _call_claude(transcript: str, model: str, api_key: str) -> dict[str, Any]:
    """Call Claude API synchronously and return parsed JSON result."""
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


async def _analyze_transcript(
    session_id: str,
    transcript_id: str,
    text: str,
    user_id: str,
) -> None:
    """Run AI analysis on a transcript and publish to ai.task.commands."""
    from app.shared.kafka.producer import get_producer, Topics
    from app.shared.core.config import settings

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
                "AI analysis done session=%s tasks=%d reports=%d",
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
