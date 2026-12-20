# CSIT Study Assistant

A course-notes Q&A assistant built for BSc. CSIT study material. It retrieves page-scoped passages from uploaded PDF notes, cites exact pages as `[doc, p.N]`, verifies every citation against the retrieved set, and refuses questions that are not supported by the provided notes.

## Current Modules

- `scripts/generate_sample_pdfs.py`: generates two self-authored sample PDFs (`OS_Notes_Sample.pdf`, 6 pages; `DBMS_Notes_Sample.pdf`, 5 pages).
- `app/ingest.py`: per-page PDF extraction, intra-page chunking, SHA-256 deduplication, scanned/empty PDF rejection, and atomic JSON index/manifest persistence.
- `app/retrieve.py`: blended word (1-2 gram) + `char_wb` (3-5 gram) TF-IDF cosine retriever with subject/document filters and an optional `SentenceTransformerRetriever` hook.
- `app/answer.py`: refusal threshold gate, deterministic grounded extractive responder (default) plus optional Ollama/OpenAI-compatible endpoint support, and `verify_citations` post-checker that strips any citation not in the retrieved chunks.
- `app/main.py`: FastAPI endpoints (`GET /health`, `GET /documents`, `POST /ingest`, `POST /ask`).

## Quick Start (Backend)

```bash
python -m app.ingest --samples --rebuild
uvicorn app.main:app --reload
```

## Corpus Rights

Only original, self-authored sample PDFs are stored in this repository. No copyrighted textbooks or third-party lecture slides are included.
