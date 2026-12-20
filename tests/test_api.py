"""API endpoint tests for CSIT Study Assistant."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient
from fpdf import FPDF

from app.answer import REFUSAL_MESSAGE
from app.config import load_settings
from app.main import create_app


def _make_pdf_bytes(text: str) -> bytes:
    pdf = FPDF(format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)
    if text:
        pdf.multi_cell(0, 6, text)
    return bytes(pdf.output())


def _client_for(tmp_path: Path, max_upload_mb: int = 10) -> TestClient:
    base = load_settings()
    settings = replace(
        base,
        data_dir=tmp_path / "data",
        auto_ingest_samples=True,
        llm_mode="extractive",
        max_upload_mb=max_upload_mb,
    )
    return TestClient(create_app(settings))


def test_health_and_documents_endpoints(tmp_path: Path) -> None:
    with _client_for(tmp_path) as client:
        health = client.get("/health")
        assert health.status_code == 200
        hdata = health.json()
        assert hdata["status"] == "ok"
        assert hdata["total_docs"] == 2
        assert hdata["total_pages"] == 11

        docs = client.get("/documents")
        assert docs.status_code == 200
        ddata = docs.json()
        assert set(ddata["subjects"]) == {"DBMS", "Operating Systems"}
        assert len(ddata["documents"]) == 2


def test_ask_in_scope_and_subject_filter(tmp_path: Path) -> None:
    with _client_for(tmp_path) as client:
        res = client.post(
            "/ask",
            json={
                "question": "What are the four ACID properties of database transactions?",
                "subject": "DBMS",
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["refused"] is False
        assert body["invalid_citations"] == []
        assert any(c["doc"] == "DBMS_Notes_Sample.pdf" and c["page"] == 3 for c in body["citations"])
        assert all(s["subject"] == "DBMS" for s in body["sources"])


def test_ask_out_of_scope_refusal(tmp_path: Path) -> None:
    with _client_for(tmp_path) as client:
        res = client.post(
            "/ask",
            json={"question": "What is the recipe for crispy sourdough bread?"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["refused"] is True
        assert body["answer"] == REFUSAL_MESSAGE
        assert body["citations"] == []


def test_ingest_upload_lifecycle_and_error_cases(tmp_path: Path) -> None:
    with _client_for(tmp_path) as client:
        # 1. Valid PDF upload
        cn_pdf = _make_pdf_bytes(
            "TCP uses a three-way handshake consisting of SYN, SYN-ACK, and ACK packets to establish a reliable connection."
        )
        ok = client.post(
            "/ingest",
            files={"file": ("CN_Notes.pdf", cn_pdf, "application/pdf")},
            data={"subject": "Computer Networks"},
        )
        assert ok.status_code == 201
        assert ok.json()["document"]["subject"] == "Computer Networks"

        # Immediately searchable
        ask = client.post(
            "/ask",
            json={"question": "How does the TCP three-way handshake work?", "subject": "Computer Networks"},
        )
        assert ask.status_code == 200
        assert ask.json()["refused"] is False
        assert ask.json()["citations"][0]["doc"] == "CN_Notes.pdf"

        # 2. Duplicate upload -> 409 Conflict
        dup = client.post(
            "/ingest",
            files={"file": ("CN_Copy.pdf", cn_pdf, "application/pdf")},
        )
        assert dup.status_code == 409

        # 3. Scanned/blank PDF -> 422 Unprocessable Entity
        blank = _make_pdf_bytes("")
        scanned = client.post(
            "/ingest",
            files={"file": ("Scanned.pdf", blank, "application/pdf")},
        )
        assert scanned.status_code == 422
        assert "scanned" in scanned.json()["detail"].lower()

        # 4. Non-PDF extension -> 400
        txt = client.post(
            "/ingest",
            files={"file": ("notes.txt", b"hello world", "text/plain")},
        )
        assert txt.status_code == 400

        # 5. Fake .pdf header -> 400
        fake_pdf = client.post(
            "/ingest",
            files={"file": ("fake.pdf", b"not actually a pdf file", "application/pdf")},
        )
        assert fake_pdf.status_code == 400
