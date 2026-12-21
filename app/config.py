"""Environment-backed runtime configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent


def _resolve_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT_DIR / path


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    samples_dir: Path
    auto_ingest_samples: bool
    default_top_k: int
    refusal_threshold: float
    chunk_size: int
    chunk_overlap: int
    max_upload_mb: int
    retriever_backend: str
    retriever_version: str
    llm_mode: str
    ollama_base_url: str
    ollama_model: str
    openai_base_url: str
    openai_api_key: str
    openai_model: str
    cors_origins: tuple[str, ...]

    @property
    def index_path(self) -> Path:
        return self.data_dir / "index.json"

    @property
    def manifest_path(self) -> Path:
        return self.data_dir / "manifest.json"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


def load_settings() -> Settings:
    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

    raw_data_dir = os.getenv("DATA_DIR")
    if raw_data_dir:
        data_dir = _resolve_path(raw_data_dir)
    elif os.getenv("VERCEL"):
        data_dir = Path("/tmp/csit-study-assistant-data")
    else:
        data_dir = _resolve_path("data")

    return Settings(
        data_dir=data_dir,
        samples_dir=_resolve_path(os.getenv("SAMPLES_DIR", "samples")),
        auto_ingest_samples=_parse_bool(os.getenv("AUTO_INGEST_SAMPLES"), True),
        default_top_k=int(os.getenv("DEFAULT_TOP_K", "4")),
        refusal_threshold=float(os.getenv("REFUSAL_THRESHOLD", "0.14")),
        chunk_size=int(os.getenv("CHUNK_SIZE", "700")),
        chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "100")),
        max_upload_mb=int(os.getenv("MAX_UPLOAD_MB", "10")),
        retriever_backend=os.getenv("RETRIEVER_BACKEND", "tfidf").strip().lower(),
        retriever_version="tfidf-word+charwb-v1",
        llm_mode=os.getenv("LLM_MODE", "extractive").strip().lower(),
        ollama_base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        openai_base_url=os.getenv("OPENAI_BASE_URL", "http://localhost:8000/v1").rstrip("/"),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        cors_origins=origins,
    )
