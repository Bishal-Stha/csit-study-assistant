"""Tests for retriever filtering, refusal gate, LLM fallback, and citation verifier."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from app.answer import REFUSAL_MESSAGE, generate_answer, verify_citations
from app.config import load_settings
from app.ingest import ingest_samples, load_store
from app.retrieve import build_retriever


def _load_sample_retriever(tmp_path: Path):
    base = load_settings()
    settings = replace(base, data_dir=tmp_path / "data", llm_mode="extractive")
    ingest_samples(settings, force_rebuild=True)
    chunks, _ = load_store(settings)
    retriever = build_retriever("tfidf")
    retriever.fit(chunks)
    return retriever, settings


def test_subject_and_doc_filter_isolation(tmp_path: Path) -> None:
    retriever, _ = _load_sample_retriever(tmp_path)

    os_only = retriever.retrieve("ACID transactions normalization", top_k=4, subject="Operating Systems")
    assert all(c["subject"] == "Operating Systems" for c in os_only)
    assert all(c["doc"] == "OS_Notes_Sample.pdf" for c in os_only)

    dbms_only = retriever.retrieve("deadlock Coffman conditions", top_k=4, subject="DBMS")
    assert all(c["subject"] == "DBMS" for c in dbms_only)

    doc_only = retriever.retrieve("paging TLB", top_k=4, doc="DBMS_Notes_Sample.pdf")
    assert all(c["doc"] == "DBMS_Notes_Sample.pdf" for c in doc_only)


def test_verify_citations_strips_fake_and_wrong_page_tags() -> None:
    retrieved = [
        {
            "chunk_id": "OS_Notes_Sample.pdf::p4::c1",
            "doc": "OS_Notes_Sample.pdf",
            "page": 4,
            "subject": "Operating Systems",
            "text": "Deadlock requires four Coffman conditions.",
            "score": 0.31,
        }
    ]
    draft = (
        "Deadlock requires four Coffman conditions [OS_Notes_Sample.pdf, p.4]. "
        "It also appears in chapter 9 [FakeBook.pdf, p.99] and page 6 [OS_Notes_Sample.pdf, p.6]."
    )
    checked = verify_citations(draft, retrieved)

    assert "[OS_Notes_Sample.pdf, p.4]" in checked["clean_answer"]
    assert "[FakeBook.pdf, p.99]" not in checked["clean_answer"]
    assert "[OS_Notes_Sample.pdf, p.6]" not in checked["clean_answer"]
    assert len(checked["valid_citations"]) == 1
    assert checked["valid_citations"][0]["tag"] == "[OS_Notes_Sample.pdf, p.4]"
    assert checked["invalid_citations"] == ["[FakeBook.pdf, p.99]", "[OS_Notes_Sample.pdf, p.6]"]
    assert checked["warnings"]


def test_refusal_on_out_of_scope_question(tmp_path: Path) -> None:
    retriever, settings = _load_sample_retriever(tmp_path)
    hits = retriever.retrieve("Who won the 2024 ICC T20 Cricket World Cup?", top_k=4)
    res = generate_answer("Who won the 2024 ICC T20 Cricket World Cup?", hits, settings)

    assert res["refused"] is True
    assert res["answer"] == REFUSAL_MESSAGE
    assert res["citations"] == []
    assert res["sources"] == []


def test_unreachable_ollama_falls_back_gracefully_with_warning(tmp_path: Path) -> None:
    retriever, settings = _load_sample_retriever(tmp_path)
    ollama_settings = replace(
        settings,
        llm_mode="ollama",
        ollama_base_url="http://127.0.0.1:19",  # closed local port
    )
    hits = retriever.retrieve("What are the four Coffman conditions for deadlock?", top_k=4)
    res = generate_answer("What are the four Coffman conditions for deadlock?", hits, ollama_settings)

    assert res["refused"] is False
    assert res["mode"] == "extractive-fallback"
    assert res["warnings"]
    assert res["invalid_citations"] == []
    assert any(c["doc"] == "OS_Notes_Sample.pdf" and c["page"] == 4 for c in res["citations"])


def test_unsupported_retriever_backend_raises_value_error() -> None:
    with pytest.raises(ValueError, match="Unsupported retriever backend"):
        build_retriever("magic-vector-db")
