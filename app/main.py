"""FastAPI service for CSIT Study Assistant."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.answer import generate_answer
from app.config import Settings, load_settings
from app.ingest import (
    DuplicateDocumentError,
    EmptyPDFError,
    IngestError,
    ensure_sample_index,
    ingest_pdf_bytes,
    load_store,
)
from app.retrieve import BaseRetriever, build_retriever


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)
    subject: str | None = Field(default=None, description="Optional subject filter")
    doc: str | None = Field(default=None, description="Optional document filename filter")
    top_k: int | None = Field(default=None, ge=1, le=10)
    threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class StudyAssistantState:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.chunks: list[dict[str, Any]] = []
        self.manifest: dict[str, Any] = {}
        self.retriever: BaseRetriever = build_retriever(settings.retriever_backend)
        self._ready = False

    def reload(self) -> None:
        self.chunks, self.manifest = load_store(self.settings)
        self.retriever = build_retriever(self.settings.retriever_backend)
        self.retriever.fit(self.chunks)
        self._ready = True

    def ensure_ready(self) -> None:
        if not self._ready:
            ensure_sample_index(self.settings)
            self.reload()


def create_app(settings: Settings | None = None) -> FastAPI:
    active_settings = settings or load_settings()
    state = StudyAssistantState(active_settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        state.ensure_ready()
        yield

    app = FastAPI(
        title="CSIT Study Assistant API",
        version="1.0.0",
        description="Page-cited Q&A assistant over CSIT course-note PDFs with refusal gating and citation verification.",
        lifespan=lifespan,
    )
    app.state.assistant = state

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(active_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict[str, Any]:
        state.ensure_ready()
        return {
            "status": "ok",
            "retriever_version": state.retriever.backend_name,
            "llm_mode": active_settings.llm_mode,
            "refusal_threshold": active_settings.refusal_threshold,
            "total_docs": state.manifest.get("total_docs", 0),
            "total_pages": state.manifest.get("total_pages", 0),
            "total_chunks": len(state.chunks),
        }

    @app.get("/documents")
    def list_documents() -> dict[str, Any]:
        state.ensure_ready()
        docs = state.manifest.get("documents", [])
        subjects = sorted({d["subject"] for d in docs})
        return {
            "documents": docs,
            "subjects": subjects,
            "total_docs": state.manifest.get("total_docs", 0),
            "total_pages": state.manifest.get("total_pages", 0),
            "total_chunks": state.manifest.get("total_chunks", 0),
            "retriever_version": state.manifest.get("retriever_version", state.retriever.backend_name),
            "updated_at": state.manifest.get("updated_at"),
        }

    @app.post("/ingest", status_code=201)
    async def ingest_upload(
        file: UploadFile = File(...),
        subject: str | None = Form(default=None),
    ) -> dict[str, Any]:
        state.ensure_ready()
        filename = Path(file.filename or "").name
        if not filename.lower().endswith(".pdf"):
            raise HTTPException(status_code=400, detail="Only .pdf files are supported.")

        pdf_bytes = await file.read()
        if len(pdf_bytes) == 0:
            raise HTTPException(status_code=422, detail="Uploaded file is empty (0 bytes).")
        if len(pdf_bytes) > active_settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File exceeds maximum allowed size of {active_settings.max_upload_mb} MB.",
            )
        if not pdf_bytes.lstrip().startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="File does not appear to be a valid PDF.")

        try:
            record = ingest_pdf_bytes(
                pdf_bytes=pdf_bytes,
                doc_name=filename,
                settings=active_settings,
                subject=subject,
            )
        except DuplicateDocumentError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except EmptyPDFError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except IngestError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        state.reload()
        return {"status": "ingested", "document": record}

    @app.post("/ask")
    def ask_question(payload: AskRequest) -> dict[str, Any]:
        state.ensure_ready()
        top_k = payload.top_k or active_settings.default_top_k
        retrieved = state.retriever.retrieve(
            query=payload.question,
            top_k=top_k,
            subject=payload.subject,
            doc=payload.doc,
        )
        result = generate_answer(
            question=payload.question,
            retrieved_chunks=retrieved,
            settings=active_settings,
            threshold=payload.threshold,
        )
        result["question"] = payload.question
        result["filters"] = {"subject": payload.subject, "doc": payload.doc}
        return result

    return app


app = create_app()
