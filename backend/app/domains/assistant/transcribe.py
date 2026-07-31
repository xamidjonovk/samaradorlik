# -*- coding: utf-8 -*-
"""Speech-to-text for the assistant, without the prompt-echo failure.

THE BUG THIS FIXES
------------------
`virtual_office.gemini._transcribe_bytes` passes `_STT_PROMPT` as a CONTENT
part alongside the audio:

    contents = [audio_part, _STT_PROMPT]

When the recording holds no recognisable speech, the most probable continuation
the model produces is that very instruction, so the hokim's "transcript" became:

    "Bu o'zbekcha audio. Faqat aytilgan matnni so'zma-so'z qaytaring, ..."

Measured, on a real stored recording (390 KB, ~16 s, mean -27.5 dB — i.e. NOT
silent):

    contents=[audio, prompt]          -> the prompt, echoed back
    contents=[prompt, audio]          -> the prompt, echoed back
    system_instruction=prompt, [audio] -> ''   (empty — the honest answer)

A different instruction ("Transcribe this audio verbatim.") returned
`[0s-0.6s] sniff / [0.6s-1.2s] swallowing`, which proves the model DOES hear the
file and that the recording simply contains breathing, not speech. The capture,
blob assembly, upload and storage hops were all verified byte-for-byte and are
not at fault.

So the instruction moves to `system_instruction`, where it cannot be echoed as
content. An empty answer then means "nothing recognised", and the caller turns
that into a plain Uzbek message instead of showing the system's own words back
to a government user.

`virtual_office/gemini.py` is deliberately NOT touched: `gemini.transcribe` also
serves `tasks/api.py` (voice-draft) and `virtual_office/service.py` (Ovoz
buyruq). Client, retry ladder and model choice are reused from it.
"""
from __future__ import annotations

import asyncio
import logging
import os
import shutil
import subprocess
import tempfile

from app.domains.virtual_office import gemini
from app.shared.core.config import settings

logger = logging.getLogger(__name__)

# Same wording the office flow uses — only its POSITION changes.
_INSTRUCTION = gemini._STT_PROMPT


def _model() -> str:
    return getattr(settings, "GEMINI_STT_MODEL", None) or "gemini-2.5-flash"


def _to_ogg_opus(audio: bytes, mime_type: str) -> tuple[bytes, str]:
    """Re-encode browser WebM/Opus into a real Ogg/Opus stream.

    `gemini._normalize_audio_mime` maps `audio/webm` onto the label
    `audio/ogg` because Gemini does not accept WebM — but the BYTES stay
    Matroska (verified: magic `1a45dfa3`, docType `webm`). Handing Matroska
    bytes to a decoder told to expect Ogg measurably degrades the result: with
    the mislabelled buffer the model still parroted part of the instruction,
    while the same recording re-encoded to genuine Ogg/Opus returned an empty
    string — the honest "nothing recognised".

    This is exactly what the meetings pipeline already does before its own
    Gemini call (`audio/finalize.py::_merge_and_encode_opus`), with the same
    ffmpeg flags. ffmpeg ships in this image (`/usr/bin/ffmpeg`), so no new
    dependency is introduced.

    Falls back to the original bytes if anything goes wrong — a transcode
    failure must never lose the hokim's recording.
    """
    head = audio[:4]
    if head == b"OggS":
        return audio, "audio/ogg"  # already what we want
    if not head == b"\x1aE\xdf\xa3":
        # Not WebM/Matroska — leave whatever it is to the existing mapping.
        return audio, gemini._normalize_audio_mime(mime_type)[0]

    tmpdir = tempfile.mkdtemp(prefix="assistant-stt-")
    src = os.path.join(tmpdir, "in.webm")
    dst = os.path.join(tmpdir, "out.ogg")
    try:
        with open(src, "wb") as fh:
            fh.write(audio)
        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", src,
                "-c:a", "libopus", "-b:a", "24k", "-ac", "1", "-ar", "16000",
                dst,
            ],
            check=True,
            capture_output=True,
            timeout=300,
        )
        with open(dst, "rb") as fh:
            out = fh.read()
        if out[:4] != b"OggS" or not out:
            raise RuntimeError("ffmpeg produced no Ogg output")
        logger.info("assistant: transcoded %d B WebM -> %d B Ogg/Opus", len(audio), len(out))
        return out, "audio/ogg"
    except Exception:  # noqa: BLE001 — degrade to the old behaviour, never fail
        logger.exception("assistant: audio transcode failed; sending original bytes")
        return audio, gemini._normalize_audio_mime(mime_type)[0]
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _transcribe_sync(audio: bytes, mime_type: str) -> str:
    from google.genai import types as gtypes

    audio, gemini_mime = _to_ogg_opus(audio, mime_type)

    inline_max = getattr(settings, "GEMINI_INLINE_AUDIO_MAX_BYTES", 19 * 1024 * 1024)
    if len(audio) > inline_max:
        # Large recordings keep using the Files API path that already exists.
        # That path shares the same echo problem, but it is reached only by
        # very long audio; converting it too would mean editing the shared
        # module. The caller's guard still catches an echo from there.
        return gemini._transcribe_via_files_api(audio, mime_type)

    try:
        part = gtypes.Part.from_bytes(data=audio, mime_type=gemini_mime)
    except Exception:  # noqa: BLE001 — SDK too old for inline bytes
        return gemini._transcribe_via_files_api(audio, mime_type)

    resp = gemini._generate_content_retry(
        _model(),
        [part],
        gtypes.GenerateContentConfig(
            temperature=0.0,
            # THE FIX: the instruction lives here, not in `contents`.
            system_instruction=_INSTRUCTION,
        ),
    )
    return (resp.text or "").strip()


async def transcribe(audio: bytes, mime_type: str) -> str:
    """Return the spoken words, or '' when nothing was recognised."""
    return await asyncio.get_event_loop().run_in_executor(
        None, _transcribe_sync, audio, mime_type
    )
