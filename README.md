# CSIT Study Assistant

A course-notes Q&A assistant built for BSc. CSIT study material. It retrieves page-scoped passages from uploaded PDF notes, cites exact pages as `[doc, p.N]`, verifies every citation against the retrieved set, and refuses questions that are not supported by the provided notes.

## What Is Built So Far

- `scripts/generate_sample_pdfs.py`: generates two original, self-authored sample PDFs in `samples/`:
  - `OS_Notes_Sample.pdf` (6 pages: processes, threads, scheduling, deadlocks, paging, virtual memory)
  - `DBMS_Notes_Sample.pdf` (5 pages: ER model, normalization, ACID transactions, indexing, SQL joins)
- `app/ingest.py`: extracts text per page with `pypdf`, chunks strictly within each page so citations never drift, rejects scanned/empty PDFs clearly, detects duplicate uploads by SHA-256 hash, and persists `data/index.json` and `data/manifest.json` atomically.

## Generate and Ingest Samples

```bash
python scripts/generate_sample_pdfs.py
python -m app.ingest --samples --rebuild
```

## Corpus Rights

Only original, self-authored sample PDFs are stored in this repository. No copyrighted textbooks or third-party lecture slides are included.
