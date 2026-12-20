"""Tests for page-aware PDF ingestion, duplicate detection, and scanned-PDF handling."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from fpdf import FPDF

from app.config import load_settings
from app.ingest import (
    DuplicateDocumentError,
    EmptyPDFError,
    chunk_page_text,
    ingest_pdf_bytes,
    ingest_samples,
    load_store,
)


def _make_pdf_bytes(pages: list[str]) -> bytes:
    pdf = FPDF(format="A4")
    for text in pages:
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        if text:
            pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


def _temp_settings(tmp_path: Path):
    base = load_settings()
    return replace(base, data_dir=tmp_path / "data", auto_ingest_samples=False)


def test_chunk_page_text_respects_size_and_overlap() -> None:
    text = " ".join(f"Sentence number {i} explains operating system scheduling clearly." for i in range(40))
    chunks = chunk_page_text(text, chunk_size=260, chunk_overlap=50)
    assert len(chunks) >= 4
    assert all(len(c) <= 260 for c in chunks)


def test_page_metadata_preserved_strictly_within_page(tmp_path: Path) -> None:
    settings = _temp_settings(tmp_path)
    p1 = "ALPHA_MARKER_PAGE1 " + ("Processes own a program counter and stack. " * 25)
    p2 = "BETA_MARKER_PAGE2 " + ("Normalization removes update anomalies. " * 25)
    pdf_bytes = _make_pdf_bytes([p1, p2])

    record = ingest_pdf_bytes(pdf_bytes, "OS_Custom.pdf", settings)
    assert record["pages"] == 2
    assert record["subject"] == "Operating Systems"

    chunks, manifest = load_store(settings)
    assert manifest["total_docs"] == 1
    assert manifest["total_pages"] == 2
    assert manifest["total_chunks"] == len(chunks)

    page1_chunks = [c for c in chunks if c["page"] == 1]
    page2_chunks = [c for c in chunks if c["page"] == 2]
    assert page1_chunks and page2_chunks
    assert all("BETA_MARKER_PAGE2" not in c["text"] for c in page1_chunks)
    assert all("ALPHA_MARKER_PAGE1" not in c["text"] for c in page2_chunks)
    assert all(c["chunk_id"].startswith("OS_Custom.pdf::p1::") for c in page1_chunks)
    assert all(c["chunk_id"].startswith("OS_Custom.pdf::p2::") for c in page2_chunks)


def test_scanned_or_blank_pdf_raises_clear_error(tmp_path: Path) -> None:
    settings = _temp_settings(tmp_path)
    blank_pdf = _make_pdf_bytes(["", "   "])
    with pytest.raises(EmptyPDFError, match="scanned or image-only"):
        ingest_pdf_bytes(blank_pdf, "Scanned_Scan.pdf", settings)


def test_empty_bytes_raises_error(tmp_path: Path) -> None:
    settings = _temp_settings(tmp_path)
    with pytest.raises(EmptyPDFError, match="0 bytes"):
        ingest_pdf_bytes(b"", "Empty.pdf", settings)


def test_duplicate_pdf_detected_by_sha256(tmp_path: Path) -> None:
    settings = _temp_settings(tmp_path)
    pdf_bytes = _make_pdf_bytes(
        ["Database transactions enforce atomicity, consistency, isolation, and durability."]
    )
    ingest_pdf_bytes(pdf_bytes, "DBMS_First.pdf", settings)

    # Even under a different filename, identical content must be rejected.
    with pytest.raises(DuplicateDocumentError, match="DBMS_First.pdf"):
        ingest_pdf_bytes(pdf_bytes, "DBMS_RenamedCopy.pdf", settings)


def test_ingest_samples_has_exact_page_counts(tmp_path: Path) -> None:
    settings = _temp_settings(tmp_path)
    ingested = ingest_samples(settings, force_rebuild=True)
    assert len(ingested) == 2
    by_name = {d["doc"]: d for d in ingested}
    assert by_name["OS_Notes_Sample.pdf"]["pages"] == 6
    assert by_name["DBMS_Notes_Sample.pdf"]["pages"] == 5
