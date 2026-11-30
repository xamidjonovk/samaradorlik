from __future__ import annotations

import io

import pytest
from docx import Document

from app.domains.audio.document_text import DocumentTextError, extract_document_text


def test_extracts_uzbek_text_file() -> None:
    text = extract_document_text(
        "Majlis bayonnomasi\n\nAkmal hisobotni juma kuni topshirsin.".encode(),
        "bayonnoma.txt",
    )

    assert text == "Majlis bayonnomasi\nAkmal hisobotni juma kuni topshirsin."


def test_extracts_docx_paragraphs_and_table() -> None:
    document = Document()
    document.add_paragraph("Yig'ilish qarori")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Ijrochi"
    table.cell(0, 1).text = "Dilshod"
    stream = io.BytesIO()
    document.save(stream)

    text = extract_document_text(stream.getvalue(), "bayonnoma.docx")

    assert "Yig'ilish qarori" in text
    assert "Ijrochi | Dilshod" in text


def test_rejects_unsupported_document_type() -> None:
    with pytest.raises(DocumentTextError, match="Faqat PDF"):
        extract_document_text(b"legacy", "bayonnoma.doc")
