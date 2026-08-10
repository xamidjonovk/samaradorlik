"""OpenAI response-relevance analysis for task submissions."""
from __future__ import annotations

import json
import logging
import pathlib
import time
from typing import List, Optional

from pydantic import BaseModel, Field, ValidationError

from app.shared.openai_client import OpenAIAPIError, complete

logger = logging.getLogger(__name__)


class TransientAnalysisError(Exception):
    """Transient OpenAI failure; retry later."""


class PermanentAnalysisError(Exception):
    """Permanent OpenAI or response-validation failure."""


class ResponseFile(BaseModel):
    """A response attachment included in multimodal analysis."""

    path: pathlib.Path
    mime_type: str = "application/octet-stream"
    filename: Optional[str] = None


class ResponseRelevance(BaseModel):
    relevance_score: int = Field(..., ge=0, le=100)
    verdict: str
    reasoning: str
    missing_aspects: List[str] = Field(default_factory=list)


class _OpenAIRelevanceSchema(BaseModel):
    relevance_score: int
    reasoning: str
    missing_aspects: List[str] = Field(default_factory=list)


def _build_prompt(task_context: dict, response_text: str, skipped_notes: list[str]) -> str:
    title = task_context.get("title") or ""
    description = task_context.get("description") or ""
    extra = task_context.get("context") or ""
    parts = [
        "Review whether an executor's work submission is relevant to the assigned task.",
        "Evaluate both the response text and every attached file.",
        "",
        "TASK:",
        f"  Title: {title}",
        f"  Description: {description}",
    ]
    if extra:
        parts.append(f"  Context: {extra}")
    parts += [
        "",
        "EXECUTOR RESPONSE TEXT:",
        response_text.strip() or "(no text provided; see attached files)",
        "",
        "Return JSON with relevance_score (0-100), reasoning, and missing_aspects.",
    ]
    if skipped_notes:
        parts += ["", "Some attachments were not analyzed:"] + [
            f"  - {note}" for note in skipped_notes
        ]
    return "\n".join(parts)


def _verdict_for(score: int) -> str:
    from app.shared.core.config import settings

    threshold = getattr(settings, "RELEVANCE_THRESHOLD", 50)
    return "irrelevant" if score < threshold else "relevant"


def _parse_result(raw_text: str) -> ResponseRelevance:
    try:
        data = json.loads(raw_text)
        parsed = _OpenAIRelevanceSchema(**data)
    except (json.JSONDecodeError, ValidationError, TypeError) as exc:
        raise PermanentAnalysisError(
            f"OpenAI relevance response is invalid: {raw_text[:200]}"
        ) from exc

    score = max(0, min(100, int(parsed.relevance_score)))
    return ResponseRelevance(
        relevance_score=score,
        verdict=_verdict_for(score),
        reasoning=parsed.reasoning,
        missing_aspects=parsed.missing_aspects,
    )


def analyze_relevance(
    task_context: dict,
    response_text: str,
    files: list[ResponseFile] | None = None,
    skipped_notes: list[str] | None = None,
) -> ResponseRelevance:
    """Score a response using ``OPENAI_MODEL`` and optional file inputs."""

    file_inputs: list[tuple[str, str, bytes]] = []
    for attachment in files or []:
        try:
            file_inputs.append(
                (
                    attachment.filename or attachment.path.name,
                    attachment.mime_type,
                    attachment.path.read_bytes(),
                )
            )
        except OSError as exc:
            raise PermanentAnalysisError(
                f"Response attachment could not be read: {attachment.path}"
            ) from exc

    prompt = _build_prompt(task_context, response_text, skipped_notes or [])
    delay = 2.0
    for attempt in range(5):
        try:
            raw_text = complete(
                system=(
                    "Return only a valid JSON object. Base the score strictly on the "
                    "task requirements and supplied response evidence."
                ),
                user=prompt,
                max_output_tokens=1200,
                json_mode=True,
                files=file_inputs,
            )
            if not raw_text:
                raise PermanentAnalysisError("OpenAI relevance response was empty")
            return _parse_result(raw_text)
        except OpenAIAPIError as exc:
            if exc.retryable and attempt < 4:
                logger.warning(
                    "OpenAI relevance attempt %d/5 failed; retrying in %.1fs: %s",
                    attempt + 1,
                    delay,
                    exc,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                continue
            error_type = TransientAnalysisError if exc.retryable else PermanentAnalysisError
            raise error_type(str(exc)) from exc

    raise TransientAnalysisError("OpenAI relevance retries exhausted")
