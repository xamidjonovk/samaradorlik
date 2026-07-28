"""Gemini response-relevance client (samaradorlik-6fo.2 / RR-2).

Scores how well an executor's TaskResponse matches its task context. Multimodal:
reads attached response files (images/pdf/docs) alongside the response text.

Reuses the audio Files-API patterns from ``app.domains.audio.gemini_client``:
- Files API upload + poll (≤180s cap)
- retry 4× on 429/5xx with exponential backoff
- transient/permanent sentinel exceptions (do-not-commit vs DLQ)
- model from ``settings.GEMINI_BATCH_MODEL``, fallback flash

Public API:
    analyze_relevance(task_context, response_text, files) -> ResponseRelevance
"""
import json
import logging
import pathlib
import time
from typing import List, Optional

from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Failure sentinels — mirror stt_worker/gemini_client (avoid circular import)
# ---------------------------------------------------------------------------

class TransientAnalysisError(Exception):
    """Transient — retry later (429/5xx, Files API timeout)."""


class PermanentAnalysisError(Exception):
    """Permanent — do not retry (4xx, invalid schema, missing key)."""


# ---------------------------------------------------------------------------
# Input / output schemas
# ---------------------------------------------------------------------------

class ResponseFile(BaseModel):
    """A response attachment to upload for multimodal analysis."""
    path: pathlib.Path
    mime_type: str = "application/octet-stream"
    filename: Optional[str] = None


class ResponseRelevance(BaseModel):
    relevance_score: int = Field(..., ge=0, le=100, description="0–100 match score")
    verdict: str = Field(..., description="'relevant' or 'irrelevant'")
    reasoning: str = Field(..., description="Short human-readable justification (executor-facing)")
    missing_aspects: List[str] = Field(
        default_factory=list,
        description="Task aspects the response fails to address",
    )


class _GeminiRelevanceSchema(BaseModel):
    """Schema Gemini must produce. verdict is derived from score in Python
    against RELEVANCE_THRESHOLD, so it is NOT requested from the model to keep
    the threshold authoritative. No 0–100 bound — the model occasionally
    returns out-of-range; the caller clamps before building ResponseRelevance."""
    relevance_score: int
    reasoning: str
    missing_aspects: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

def _build_prompt(task_context: dict, response_text: str, skipped_notes: list[str]) -> str:
    title = task_context.get("title") or ""
    description = task_context.get("description") or ""
    extra = task_context.get("context") or ""

    parts = [
        "You are reviewing whether an executor's work submission is relevant to "
        "the assigned task. Score how well the response (text + any attached "
        "files) satisfies the task's requirements.",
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
        "Return a relevance_score from 0 (unrelated) to 100 (fully addresses the "
        "task), a short reasoning the executor can read, and missing_aspects: "
        "concrete task requirements the response fails to cover.",
    ]
    if skipped_notes:
        parts += ["", "NOTE — some attachments were not analyzed:"] + [
            f"  - {n}" for n in skipped_notes
        ]
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

def _get_gemini_client():
    """Return a cached google-genai client (loaded once per worker process)."""
    if not hasattr(_get_gemini_client, "_client"):
        try:
            from google import genai  # type: ignore[import]
        except ImportError as exc:
            raise PermanentAnalysisError(
                "google-genai package not installed; cannot analyze relevance"
            ) from exc

        from app.shared.core.config import settings

        api_key = getattr(settings, "GEMINI_API_KEY", "") or ""
        if not api_key:
            raise PermanentAnalysisError(
                "GEMINI_API_KEY is not set; cannot use relevance_client"
            )
        _get_gemini_client._client = genai.Client(api_key=api_key)
        logger.info("Gemini relevance client initialised")
    return _get_gemini_client._client


def _is_retryable(exc_str: str) -> bool:
    return (
        "429" in exc_str
        or "RESOURCE_EXHAUSTED" in exc_str
        or "500" in exc_str
        or "502" in exc_str
        or "503" in exc_str
    )


def _upload_and_wait(client, gtypes, f: ResponseFile):
    """Upload one file via Files API and poll to ACTIVE (180s cap)."""
    try:
        uploaded = client.files.upload(
            file=str(f.path),
            config=gtypes.UploadFileConfig(mime_type=f.mime_type),
        )
    except Exception as exc:
        exc_str = str(exc)
        if _is_retryable(exc_str):
            raise TransientAnalysisError(f"Files API upload failed (transient): {exc_str}") from exc
        raise PermanentAnalysisError(f"Files API upload failed (permanent): {exc_str}") from exc

    deadline = time.time() + 180
    while True:
        state = str(getattr(uploaded, "state", "")).upper()
        if "ACTIVE" in state or "PROCESSED" in state:
            return uploaded
        if "FAILED" in state or "ERROR" in state:
            raise PermanentAnalysisError(
                f"Gemini Files API file entered FAILED state: {getattr(uploaded, 'name', '?')}"
            )
        if time.time() > deadline:
            raise TransientAnalysisError(
                f"Gemini Files API upload still PROCESSING after 180s: "
                f"{getattr(uploaded, 'name', '?')}"
            )
        time.sleep(3)
        try:
            uploaded = client.files.get(name=uploaded.name)
        except Exception as poll_exc:
            raise TransientAnalysisError(f"Files API poll failed: {poll_exc}") from poll_exc


def analyze_relevance(
    task_context: dict,
    response_text: str,
    files: list[ResponseFile] | None = None,
    skipped_notes: list[str] | None = None,
) -> ResponseRelevance:
    """Score a TaskResponse's relevance to its task via Gemini (multimodal).

    Args:
        task_context: {"title", "description", "context"?} of the task.
        response_text: executor's response comment (may be empty if files-only).
        files: attachments to upload for multimodal reading (already size-filtered).
        skipped_notes: human notes about attachments that were skipped (oversize),
            surfaced in the prompt and echoed into reasoning by the worker.

    Returns:
        ResponseRelevance with score/verdict/reasoning/missing_aspects.

    Raises:
        TransientAnalysisError: 429/5xx or Files API timeout — retry.
        PermanentAnalysisError: 4xx, schema invalid, missing key — no retry.
    """
    from app.shared.core.config import settings

    files = files or []
    skipped_notes = skipped_notes or []

    model_name = getattr(settings, "GEMINI_BATCH_MODEL", "gemini-2.5-pro")
    client = _get_gemini_client()

    try:
        from google.genai import types as gtypes  # type: ignore[import]
    except ImportError as exc:
        raise PermanentAnalysisError("google-genai not installed") from exc

    uploaded_parts = [_upload_and_wait(client, gtypes, f) for f in files]

    prompt = _build_prompt(task_context, response_text, skipped_notes)
    contents: list = [*uploaded_parts, prompt]

    result = _generate(client, model_name, contents, gtypes)
    if result is not None:
        return result

    fallback_model = getattr(settings, "GEMINI_BATCH_FALLBACK_MODEL", "gemini-2.5-flash")
    logger.warning(
        "Relevance model=%s returned empty — trying fallback model=%s",
        model_name, fallback_model,
    )
    fallback = _generate(client, fallback_model, contents, gtypes, max_retries=0)
    if fallback is not None:
        return fallback

    raise PermanentAnalysisError(
        f"gemini_empty_response: relevance analysis returned empty on "
        f"model={model_name} and fallback={fallback_model}"
    )


def _verdict_for(score: int) -> str:
    from app.shared.core.config import settings
    threshold = getattr(settings, "RELEVANCE_THRESHOLD", 50)
    return "irrelevant" if score < threshold else "relevant"


def _has_text(response) -> bool:
    try:
        _ = response.text
        return True
    except Exception:
        return False


def _generate(client, model_name, contents, gtypes, max_retries: int = 4):
    """Call generate_content, retrying on empty/transient. Returns
    ResponseRelevance or None (empty) — caller decides fallback."""
    delay = 2.0
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=gtypes.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GeminiRelevanceSchema,
                ),
            )

            if getattr(response, "usage_metadata", None):
                um = response.usage_metadata
                logger.info(
                    "Gemini relevance usage model=%s prompt=%s output=%s total=%s",
                    model_name,
                    getattr(um, "prompt_token_count", "?"),
                    getattr(um, "candidates_token_count", "?"),
                    getattr(um, "total_token_count", "?"),
                )

            finish_reason = None
            candidates = getattr(response, "candidates", None) or []
            if candidates:
                finish_reason = getattr(candidates[0], "finish_reason", None)
            finish_reason_str = str(finish_reason) if finish_reason is not None else ""
            non_stop_finish = finish_reason_str and not finish_reason_str.endswith(
                ("STOP", "FINISH_REASON_UNSPECIFIED")
            )

            raw_text = (response.text or "").strip() if _has_text(response) else ""

            if not raw_text and non_stop_finish:
                raise PermanentAnalysisError(
                    f"gemini_blocked_{finish_reason_str.lower()}: empty text with "
                    f"finish_reason={finish_reason_str} model={model_name}"
                )

            if not raw_text:
                if attempt < max_retries:
                    logger.warning(
                        "Relevance empty (attempt %d/%d) — retry in %.1fs",
                        attempt + 1, max_retries, delay,
                    )
                    time.sleep(delay)
                    delay = min(delay * 2, 30.0)
                    continue
                return None

            if raw_text.startswith("```"):
                lines = raw_text.splitlines()
                raw_text = "\n".join(lines[1:-1]) if len(lines) > 2 else raw_text

            try:
                data = json.loads(raw_text)
            except json.JSONDecodeError as parse_exc:
                raise PermanentAnalysisError(
                    f"Gemini returned non-JSON (first 200): {raw_text[:200]}"
                ) from parse_exc

            try:
                parsed = _GeminiRelevanceSchema(**data)
            except (ValidationError, TypeError) as val_exc:
                raise PermanentAnalysisError(
                    f"Relevance schema validation failed: {val_exc}"
                ) from val_exc

            score = max(0, min(100, int(parsed.relevance_score)))
            return ResponseRelevance(
                relevance_score=score,
                verdict=_verdict_for(score),
                reasoning=parsed.reasoning,
                missing_aspects=parsed.missing_aspects,
            )

        except (TransientAnalysisError, PermanentAnalysisError):
            raise
        except Exception as exc:
            exc_str = str(exc)
            if attempt < max_retries and _is_retryable(exc_str):
                logger.warning(
                    "Relevance generate attempt %d/%d failed (%s), retry in %.1fs",
                    attempt + 1, max_retries, exc_str[:120], delay,
                )
                time.sleep(delay)
                delay = min(delay * 2, 30.0)
                last_exc = exc
                continue
            if _is_retryable(exc_str):
                raise TransientAnalysisError(str(exc)) from exc
            raise PermanentAnalysisError(str(exc)) from exc

    raise TransientAnalysisError(f"Exhausted retries: {last_exc}")
