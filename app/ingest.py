"""Page-aware PDF ingestion with SHA-256 deduplication and scanned-PDF detection.

Chunks are strictly created *within* each page so every chunk maps to a single
exact (doc, page) citation and page numbers can never drift across boundaries.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.config import Settings, load_settings

MIN_DOCUMENT_CHARS = 40
MIN_PAGE_CHARS = 15


class IngestError(Exception):
    """Base error for PDF ingestion failures."""


class EmptyPDFError(IngestError):
    """Raised when a PDF contains no extractable text (e.g., scanned/image-only)."""


class DuplicateDocumentError(IngestError):
    """Raised when a PDF with the same SHA-256 content hash is already indexed."""

    def __init__(self, doc_name: str, existing_doc: str, sha256: str) -> None:
        self.doc_name = doc_name
        self.existing_doc = existing_doc
        self.sha256 = sha256
        super().__init__(
            f"Duplicate PDF detected: '{doc_name}' matches already-indexed "
            f"'{existing_doc}' (sha256={sha256[:12]}...)."
        )


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def infer_subject(doc_name: str, explicit_subject: str | None = None) -> str:
    if explicit_subject and explicit_subject.strip():
        return explicit_subject.strip()
    stem = Path(doc_name).stem.lower()
    if stem.startswith("os_") or "operating" in stem or stem == "os":
        return "Operating Systems"
    if stem.startswith("dbms") or "database" in stem:
        return "DBMS"
    if stem.startswith("cn_") or "network" in stem:
        return "Computer Networks"
    if stem.startswith("ai_") or "artificial" in stem:
        return "Artificial Intelligence"
    if stem.startswith("dsa_") or "algorithm" in stem:
        return "DSA"
    return "General"


def clean_text(text: str) -> str:
    # Normalize line breaks and collapse repeated spaces while preserving sentence flow.
    text = text.replace("\x00", " ").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{2,}", "\n\n", text)
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r" +", " ", text)
    return text.strip()


def chunk_page_text(
    text: str,
    chunk_size: int = 700,
    chunk_overlap: int = 100,
) -> list[str]:
    """Split a single page's text into overlapping chunks without breaking words."""
    normalized = clean_text(text)
    if not normalized:
        return []
    if len(normalized) <= chunk_size:
        return [normalized]

    # Split into sentences first to keep chunks readable and coherent.
    sentences = re.split(r"(?<=[.!?])\s+", normalized)
    chunks: list[str] = []
    current = ""

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue

        # Handle an unusually long single sentence cleanly by character window.
        if len(sent) > chunk_size:
            if current:
                chunks.append(current.strip())
                current = ""
            step = max(chunk_size - chunk_overlap, 1)
            for start in range(0, len(sent), step):
                piece = sent[start : start + chunk_size].strip()
                if piece:
                    chunks.append(piece)
                if start + chunk_size >= len(sent):
                    break
            continue

        candidate = f"{current} {sent}".strip() if current else sent
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            chunks.append(current.strip())
            if chunk_overlap > 0:
                tail = current[-chunk_overlap:].strip()
                # Trim partial leading word from overlap tail.
                if " " in tail and len(current) > chunk_overlap:
                    tail = tail.split(" ", 1)[1].strip()
                current = f"{tail} {sent}".strip() if len(f"{tail} {sent}") <= chunk_size else sent
            else:
                current = sent

    if current.strip():
        chunks.append(current.strip())

    return chunks


def extract_pages_from_bytes(pdf_bytes: bytes, doc_name: str) -> list[dict[str, Any]]:
    """Extract cleaned text per 1-indexed page and fail clearly on scanned/empty PDFs."""
    if not pdf_bytes:
        raise EmptyPDFError(f"'{doc_name}' is empty (0 bytes).")

    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except (PdfReadError, Exception) as exc:
        raise IngestError(f"Failed to parse PDF '{doc_name}': {exc}") from exc

    if len(reader.pages) == 0:
        raise EmptyPDFError(f"'{doc_name}' contains 0 pages.")

    pages: list[dict[str, Any]] = []
    total_chars = 0
    for idx, page in enumerate(reader.pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception as exc:
            raise IngestError(f"Could not extract text from '{doc_name}' page {idx}: {exc}") from exc
        cleaned = clean_text(raw)
        total_chars += len(cleaned)
        if len(cleaned) >= MIN_PAGE_CHARS:
            pages.append({"page": idx, "text": cleaned})

    if total_chars < MIN_DOCUMENT_CHARS or not pages:
        raise EmptyPDFError(
            f"'{doc_name}' appears to be scanned or image-only (extracted only "
            f"{total_chars} characters of text). Please upload a text-based PDF or run OCR first."
        )

    return pages


def _empty_manifest(settings: Settings) -> dict[str, Any]:
    return {
        "retriever_version": settings.retriever_version,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "total_docs": 0,
        "total_pages": 0,
        "total_chunks": 0,
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "documents": [],
    }


def load_store(settings: Settings) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not settings.index_path.exists() or not settings.manifest_path.exists():
        return [], _empty_manifest(settings)

    with settings.index_path.open("r", encoding="utf-8") as f:
        chunks = json.load(f)
    with settings.manifest_path.open("r", encoding="utf-8") as f:
        manifest = json.load(f)
    return chunks, manifest


def save_store(
    settings: Settings,
    chunks: list[dict[str, Any]],
    manifest: dict[str, Any],
) -> None:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    manifest["total_docs"] = len(manifest["documents"])
    manifest["total_pages"] = sum(d["pages"] for d in manifest["documents"])
    manifest["total_chunks"] = len(chunks)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat()
    manifest["retriever_version"] = settings.retriever_version
    manifest["chunk_size"] = settings.chunk_size
    manifest["chunk_overlap"] = settings.chunk_overlap

    # Atomic replace via temp files in the same directory.
    tmp_index = settings.index_path.with_suffix(".json.tmp")
    tmp_manifest = settings.manifest_path.with_suffix(".json.tmp")
    tmp_index.write_text(json.dumps(chunks, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp_index.replace(settings.index_path)
    tmp_manifest.replace(settings.manifest_path)


def ingest_pdf_bytes(
    pdf_bytes: bytes,
    doc_name: str,
    settings: Settings,
    subject: str | None = None,
) -> dict[str, Any]:
    """Ingest a PDF byte stream into the persisted page-aware JSON index."""
    safe_name = Path(doc_name).name
    sha256 = compute_sha256(pdf_bytes)
    resolved_subject = infer_subject(safe_name, subject)

    chunks, manifest = load_store(settings)
    for existing in manifest["documents"]:
        if existing["sha256"] == sha256:
            raise DuplicateDocumentError(
                doc_name=safe_name,
                existing_doc=existing["doc"],
                sha256=sha256,
            )

    pages = extract_pages_from_bytes(pdf_bytes, safe_name)

    new_chunks: list[dict[str, Any]] = []
    for page_entry in pages:
        page_num = page_entry["page"]
        page_chunks = chunk_page_text(
            page_entry["text"],
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        for chunk_idx, text in enumerate(page_chunks, start=1):
            chunk_id = f"{safe_name}::p{page_num}::c{chunk_idx}"
            new_chunks.append(
                {
                    "chunk_id": chunk_id,
                    "doc": safe_name,
                    "page": page_num,
                    "subject": resolved_subject,
                    "doc_hash": sha256,
                    "text": text,
                }
            )

    doc_record = {
        "doc": safe_name,
        "subject": resolved_subject,
        "sha256": sha256,
        "pages": len(pages),
        "chunks": len(new_chunks),
        "size_bytes": len(pdf_bytes),
        "ingested_at": datetime.now(timezone.utc).isoformat(),
    }

    chunks.extend(new_chunks)
    manifest["documents"].append(doc_record)
    save_store(settings, chunks, manifest)
    return doc_record


def ingest_pdf_path(
    pdf_path: Path,
    settings: Settings,
    subject: str | None = None,
) -> dict[str, Any]:
    return ingest_pdf_bytes(pdf_path.read_bytes(), pdf_path.name, settings, subject=subject)


def ingest_samples(settings: Settings, force_rebuild: bool = False) -> list[dict[str, Any]]:
    """Ingest all PDFs in settings.samples_dir (skipping duplicates)."""
    if force_rebuild:
        for path in (settings.index_path, settings.manifest_path):
            if path.exists():
                path.unlink()

    if not settings.samples_dir.exists():
        return []

    results: list[dict[str, Any]] = []
    for pdf_path in sorted(settings.samples_dir.glob("*.pdf")):
        try:
            results.append(ingest_pdf_path(pdf_path, settings))
        except DuplicateDocumentError:
            continue
    return results


def ensure_sample_index(settings: Settings) -> None:
    chunks, _ = load_store(settings)
    if not chunks and settings.auto_ingest_samples:
        ingest_samples(settings)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest course PDFs into the local JSON index.")
    parser.add_argument("--samples", action="store_true", help="Ingest PDFs from samples/.")
    parser.add_argument("--rebuild", action="store_true", help="Clear existing index before ingesting.")
    parser.add_argument("--pdf", type=Path, help="Ingest a single PDF file.")
    parser.add_argument("--subject", type=str, default=None, help="Optional subject label for --pdf.")
    args = parser.parse_args()

    settings = load_settings()
    if args.rebuild and not args.samples and not args.pdf:
        ingest_samples(settings, force_rebuild=True)
    elif args.samples:
        ingested = ingest_samples(settings, force_rebuild=args.rebuild)
        print(f"Ingested {len(ingested)} sample PDF(s) into {settings.data_dir}")
    elif args.pdf:
        record = ingest_pdf_path(args.pdf, settings, subject=args.subject)
        print(json.dumps(record, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
