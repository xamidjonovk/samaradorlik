"""Synchronous OpenAI transports shared by API and worker processes."""
from __future__ import annotations

import base64
import subprocess
from typing import Any

import httpx

from app.shared.core.config import settings

_CHAT_COMPLETIONS_URL = "https://api.openai.com/v1/chat/completions"
_RESPONSES_URL = "https://api.openai.com/v1/responses"
_TRANSCRIPTIONS_URL = "https://api.openai.com/v1/audio/transcriptions"
_MAX_FILE_INPUT_BYTES = 50 * 1024 * 1024
_MAX_AUDIO_BYTES = 25 * 1024 * 1024
_SUPPORTED_AUDIO_MIMES = {
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/mpga",
    "audio/m4a",
    "audio/wav",
    "audio/webm",
}

# The transcription API does not accept every ISO-639 language code supported
# by local Whisper. In particular, sending ``uz`` currently returns HTTP 400.
# Keep the language in the prompt, but omit the provider parameter so OpenAI can
# identify Uzbek speech without forcing the slow local-fallback path.
_UNSUPPORTED_TRANSCRIPTION_LANGUAGE_PARAMS = {"uz", "uz-uz"}


class OpenAIAPIError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        transient: bool = False,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.transient = transient

    @property
    def retryable(self) -> bool:
        return self.transient or self.status_code == 429 or bool(
            self.status_code and self.status_code >= 500
        )


def _auth_headers() -> dict[str, str]:
    if not settings.OPENAI_API_KEY:
        raise OpenAIAPIError("OPENAI_API_KEY sozlanmagan")
    return {"Authorization": f"Bearer {settings.OPENAI_API_KEY}"}


def _raise_http_error(exc: httpx.HTTPStatusError) -> None:
    detail = exc.response.text[:500]
    raise OpenAIAPIError(
        f"OpenAI API xatosi ({exc.response.status_code}): {detail}",
        status_code=exc.response.status_code,
    ) from exc


def _message_text(data: dict[str, Any]) -> str:
    content = data["choices"][0]["message"]["content"]
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            str(part.get("text") or "")
            for part in content
            if isinstance(part, dict)
        ).strip()
    return ""


def _prepare_audio(
    audio: bytes,
    *,
    filename: str,
    mime_type: str,
) -> tuple[bytes, str, str]:
    normalized_mime = mime_type.split(";", 1)[0].strip().lower()
    if normalized_mime in _SUPPORTED_AUDIO_MIMES:
        return audio, filename, normalized_mime

    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                "pipe:0",
                "-c:a",
                "libopus",
                "-f",
                "webm",
                "pipe:1",
            ],
            input=audio,
            capture_output=True,
            check=True,
            timeout=120,
        )
    except FileNotFoundError as exc:
        raise OpenAIAPIError(
            "ffmpeg o'rnatilmagan; audio formatini aylantirib bo'lmadi"
        ) from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise OpenAIAPIError(
            f"Audio formatini WebM ga aylantirib bo'lmadi: {exc}"
        ) from exc
    return result.stdout, "audio.webm", "audio/webm"


def complete(
    *,
    system: str,
    user: str,
    max_output_tokens: int,
    json_mode: bool = False,
    files: list[tuple[str, str, bytes]] | None = None,
    timeout_seconds: float = 120.0,
) -> str:
    if not settings.OPENAI_MODEL:
        raise OpenAIAPIError("OPENAI_MODEL sozlanmagan")

    user_content: str | list[dict[str, Any]] = user
    if files:
        total_bytes = sum(len(data) for _, _, data in files)
        if total_bytes > _MAX_FILE_INPUT_BYTES:
            raise OpenAIAPIError("OpenAI fayl kirishi 50 MB limitdan oshdi")
        content: list[dict[str, Any]] = []
        for filename, mime_type, data in files:
            encoded = base64.b64encode(data).decode("ascii")
            data_url = f"data:{mime_type};base64,{encoded}"
            if mime_type.startswith("image/"):
                content.append(
                    {"type": "image_url", "image_url": {"url": data_url}}
                )
            else:
                content.append(
                    {
                        "type": "file",
                        "file": {"filename": filename, "file_data": data_url},
                    }
                )
        content.append({"type": "text", "text": user})
        user_content = content

    payload: dict[str, Any] = {
        "model": settings.OPENAI_MODEL,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ],
        "max_completion_tokens": max_output_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        response = httpx.post(
            _CHAT_COMPLETIONS_URL,
            headers={
                **_auth_headers(),
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=max(1.0, float(timeout_seconds)),
        )
        response.raise_for_status()
        data = response.json()
        return _message_text(data)
    except httpx.HTTPStatusError as exc:
        _raise_http_error(exc)
    except httpx.HTTPError as exc:
        raise OpenAIAPIError(
            f"OpenAI javobini olib bo'lmadi: {exc}", transient=True
        ) from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIAPIError(f"OpenAI javobi noto'g'ri: {exc}") from exc


def complete_with_web_search(
    *, system: str, user: str, max_output_tokens: int, files: list[tuple[str, str, bytes]] | None = None, timeout_seconds: float = 120.0,
) -> tuple[str, list[dict[str, str]]]:
    """Return JSON text plus the public URLs used by the Responses web-search tool."""
    if not settings.OPENAI_MODEL:
        raise OpenAIAPIError("OPENAI_MODEL sozlanmagan")
    response_input: str | list[dict[str, Any]] = user
    if files:
        content: list[dict[str, Any]] = []
        for filename, mime_type, file_data in files:
            encoded = base64.b64encode(file_data).decode("ascii")
            if mime_type.startswith("image/"):
                content.append({"type": "input_image", "image_url": f"data:{mime_type};base64,{encoded}"})
            else:
                content.append({"type": "input_file", "filename": filename, "file_data": f"data:{mime_type};base64,{encoded}"})
        content.append({"type": "input_text", "text": user})
        response_input = [{"role": "user", "content": content}]
    payload = {
        "model": settings.OPENAI_MODEL,
        "instructions": system,
        "input": response_input,
        "tools": [{"type": "web_search", "search_context_size": "medium"}],
        "text": {"format": {"type": "json_object"}},
        "max_output_tokens": max_output_tokens,
        "store": False,
    }
    try:
        response = httpx.post(
            _RESPONSES_URL,
            headers={**_auth_headers(), "Content-Type": "application/json"},
            json=payload,
            timeout=max(1.0, float(timeout_seconds)),
        )
        response.raise_for_status()
        data = response.json()
        text_parts: list[str] = []
        sources: dict[str, dict[str, str]] = {}
        for item in data.get("output", []):
            if item.get("type") == "message":
                for part in item.get("content", []):
                    if part.get("type") != "output_text":
                        continue
                    text_parts.append(str(part.get("text") or ""))
                    for annotation in part.get("annotations", []):
                        if annotation.get("type") == "url_citation" and annotation.get("url"):
                            url = str(annotation["url"])
                            sources[url] = {"url": url, "title": str(annotation.get("title") or url)}
            if item.get("type") == "web_search_call":
                for source in (item.get("action") or {}).get("sources", []):
                    if source.get("url"):
                        url = str(source["url"])
                        sources[url] = {"url": url, "title": str(source.get("title") or url)}
        output = "".join(text_parts).strip()
        if not output:
            raise OpenAIAPIError("OpenAI web qidiruv javobi bo'sh")
        return output, list(sources.values())
    except httpx.HTTPStatusError as exc:
        _raise_http_error(exc)
    except httpx.HTTPError as exc:
        raise OpenAIAPIError(f"OpenAI web qidiruv javobini olib bo'lmadi: {exc}", transient=True) from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise OpenAIAPIError(f"OpenAI web qidiruv javobi noto'g'ri: {exc}") from exc


def transcribe_audio(
    audio: bytes,
    *,
    filename: str,
    mime_type: str,
    prompt: str | None = None,
    language: str | None = None,
    diarize: bool = False,
) -> dict[str, Any]:
    audio, filename, mime_type = _prepare_audio(
        audio,
        filename=filename,
        mime_type=mime_type,
    )
    if len(audio) > _MAX_AUDIO_BYTES:
        raise OpenAIAPIError("OpenAI transkripsiya fayli 25 MB limitdan oshdi")

    model = (
        settings.OPENAI_DIARIZATION_MODEL
        if diarize
        else settings.OPENAI_STT_MODEL
    )
    if not model:
        setting = "OPENAI_DIARIZATION_MODEL" if diarize else "OPENAI_STT_MODEL"
        raise OpenAIAPIError(f"{setting} sozlanmagan")

    form: dict[str, str] = {"model": model}
    normalized_language = (language or "").strip().lower()
    if language and normalized_language not in _UNSUPPORTED_TRANSCRIPTION_LANGUAGE_PARAMS:
        form["language"] = language
    if diarize:
        form.update(
            response_format="diarized_json",
            chunking_strategy="auto",
        )
    elif prompt:
        form["prompt"] = prompt

    try:
        response = httpx.post(
            _TRANSCRIPTIONS_URL,
            headers=_auth_headers(),
            data=form,
            files={"file": (filename, audio, mime_type)},
            timeout=max(
                1.0,
                float(getattr(settings, "OPENAI_STT_TIMEOUT_SECONDS", 90.0)),
            ),
        )
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise TypeError("transkripsiya javobi obyekt emas")
        return data
    except httpx.HTTPStatusError as exc:
        _raise_http_error(exc)
    except httpx.HTTPError as exc:
        raise OpenAIAPIError(
            f"OpenAI transkripsiya javobini olib bo'lmadi: {exc}",
            transient=True,
        ) from exc
    except (TypeError, ValueError) as exc:
        raise OpenAIAPIError(
            f"OpenAI transkripsiya javobi noto'g'ri: {exc}"
        ) from exc
