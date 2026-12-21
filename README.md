# CSIT Study Assistant

A course-notes Q&A assistant built for BSc. CSIT study material. It retrieves page-scoped passages from uploaded PDF notes, cites exact pages as `[doc, p.N]`, verifies every citation against the retrieved set, and refuses questions that are not supported by the provided notes.

## Current Modules

- `scripts/generate_sample_pdfs.py`: generates two self-authored sample PDFs (`OS_Notes_Sample.pdf`, 6 pages; `DBMS_Notes_Sample.pdf`, 5 pages).
- `app/ingest.py`: per-page PDF extraction, intra-page chunking, SHA-256 deduplication, scanned/empty PDF rejection, and atomic JSON index/manifest persistence.
- `app/retrieve.py`: blended word (1-2 gram) + `char_wb` (3-5 gram) TF-IDF cosine retriever with subject/document filters and an optional `SentenceTransformerRetriever` hook.
- `app/answer.py`: refusal threshold gate, deterministic grounded extractive responder (default) plus optional Ollama/OpenAI-compatible endpoint support, and `verify_citations` post-checker.
- `app/main.py`: FastAPI endpoints (`GET /health`, `GET /documents`, `POST /ingest`, `POST /ask`).
- `eval/questions.jsonl` & `eval/run_eval.py`: 36-question evaluation set (24 in-scope, 12 out-of-scope) with refusal threshold sweep saving `eval/results.json` and `eval/results.txt`.
- `tests/` & `.github/workflows/ci.yml`: 16 pytest checks (page metadata, scanned PDF errors, SHA-256 deduplication, filter isolation, citation stripping, refusals, API endpoints, and eval regression) plus CI.
- `frontend/`: React + Vite study workspace with subject/document filters, starter questions, clickable `[doc, p.N]` citations with expandable source passages, refusal cards, and PDF upload.

## Frontend (React + Vite)

Start the FastAPI backend on port `8000` and run the Vite dev server (proxies `/api/*` to `http://127.0.0.1:8000`):

```bash
uvicorn app.main:app --reload
cd frontend
pnpm install --allow-build=esbuild
pnpm run dev
```

To build for production:

```bash
cd frontend && pnpm run build
```

## Evaluation Snapshot (`REFUSAL_THRESHOLD=0.14`)

- Citation accuracy (answered in-scope): 23/23 (100.0%)
- In-scope answer hit rate: 20/24 (83.3%)
- Out-of-scope refusal recall: 11/12 (91.7%)
- False refusal rate: 1/24 (4.2%)
- Invalid/hallucinated citations: 0

## Corpus Rights

Only original, self-authored sample PDFs are stored in this repository. No copyrighted textbooks or third-party lecture slides are included.
