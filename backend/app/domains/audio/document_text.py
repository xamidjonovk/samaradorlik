"""Matnli yig'ilish hujjatlaridan tahlil qilinadigan matnni ajratish."""
from __future__ import annotations

import io
from pathlib import Path


class DocumentTextError(ValueError):
    """Yuklangan hujjat turi yoki mazmuni yaroqsiz bo'lsa ko'tariladi."""


SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
# Kafka JSON serializer escapes Cyrillic as ``\uXXXX``; keep the final-analysis
# event comfortably below Kafka's default 1 MB message limit.
MAX_EXTRACTED_CHARS = 100_000


def _extract_pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def _extract_docx(data: bytes) -> str:
    from docx import Document

    document = Document(io.BytesIO(data))
    lines = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            lines.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(lines)


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentTextError("Matnli fayl kodirovkasini aniqlab bo'lmadi")


def extract_document_text(data: bytes, filename: str) -> str:
    """PDF, DOCX, TXT yoki Markdown fayldan normalizatsiyalangan matn qaytaradi."""

    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise DocumentTextError("Faqat PDF, DOCX, TXT yoki MD fayl yuklash mumkin")

    try:
        if suffix == ".pdf":
            text = _extract_pdf(data)
        elif suffix == ".docx":
            text = _extract_docx(data)
        else:
            text = _decode_text(data)
    except DocumentTextError:
        raise
    except Exception as exc:
        raise DocumentTextError("Hujjat matnini o'qib bo'lmadi") from exc

    normalized = "\n".join(line.strip() for line in text.splitlines() if line.strip())
    if not normalized:
        raise DocumentTextError("Hujjatdan matn topilmadi")
    return normalized[:MAX_EXTRACTED_CHARS]
