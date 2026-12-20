"""TF-IDF (word + char_wb) cosine retriever with optional subject/document filters.

Includes a clean extension hook for SentenceTransformers without making heavy
deep-learning packages a required dependency.
"""

from __future__ import annotations

from typing import Any, Protocol

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel


class BaseRetriever(Protocol):
    """Minimal retriever contract shared by TF-IDF and dense embedding backends."""

    backend_name: str

    def fit(self, chunks: list[dict[str, Any]]) -> None: ...

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        subject: str | None = None,
        doc: str | None = None,
    ) -> list[dict[str, Any]]: ...


class TfidfRetriever:
    """Blended word (1-2 gram) and char_wb (3-5 gram) TF-IDF cosine retriever."""

    backend_name = "tfidf-word+charwb-v1"

    def __init__(self, word_weight: float = 0.7, char_weight: float = 0.3) -> None:
        self.word_weight = word_weight
        self.char_weight = char_weight
        self.chunks: list[dict[str, Any]] = []
        self._word_vec = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True,
        )
        self._char_vec = TfidfVectorizer(
            lowercase=True,
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
        )
        self._word_matrix = None
        self._char_matrix = None

    def fit(self, chunks: list[dict[str, Any]]) -> None:
        self.chunks = list(chunks)
        if not self.chunks:
            self._word_matrix = None
            self._char_matrix = None
            return
        texts = [c["text"] for c in self.chunks]
        self._word_matrix = self._word_vec.fit_transform(texts)
        self._char_matrix = self._char_vec.fit_transform(texts)

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        subject: str | None = None,
        doc: str | None = None,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip() or not self.chunks or self._word_matrix is None:
            return []

        norm_subject = subject.strip().lower() if subject else None
        norm_doc = doc.strip().lower() if doc else None

        candidate_indices = [
            idx
            for idx, chunk in enumerate(self.chunks)
            if (not norm_subject or chunk.get("subject", "").lower() == norm_subject)
            and (not norm_doc or chunk.get("doc", "").lower() == norm_doc)
        ]
        if not candidate_indices:
            return []

        q_word = self._word_vec.transform([query])
        q_char = self._char_vec.transform([query])

        word_scores = linear_kernel(q_word, self._word_matrix[candidate_indices]).ravel()
        char_scores = linear_kernel(q_char, self._char_matrix[candidate_indices]).ravel()
        blended = self.word_weight * word_scores + self.char_weight * char_scores

        k = max(1, min(top_k, len(candidate_indices)))
        top_order = np.argsort(blended)[::-1][:k]

        results: list[dict[str, Any]] = []
        for rank, local_idx in enumerate(top_order, start=1):
            score = float(blended[local_idx])
            if score <= 0.0:
                continue
            chunk = self.chunks[candidate_indices[local_idx]]
            results.append(
                {
                    "rank": rank,
                    "chunk_id": chunk["chunk_id"],
                    "doc": chunk["doc"],
                    "page": int(chunk["page"]),
                    "subject": chunk["subject"],
                    "text": chunk["text"],
                    "score": round(score, 4),
                    "word_score": round(float(word_scores[local_idx]), 4),
                    "char_score": round(float(char_scores[local_idx]), 4),
                }
            )
        return results


class SentenceTransformerRetriever:
    """Optional dense embedding backend hook (requires sentence-transformers)."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "RETRIEVER_BACKEND='sentence-transformers' requires the optional "
                "`sentence-transformers` package. Install it or keep RETRIEVER_BACKEND=tfidf."
            ) from exc
        self.model_name = model_name
        self.backend_name = f"st-{model_name}"
        self._model = SentenceTransformer(model_name)
        self.chunks: list[dict[str, Any]] = []
        self._embeddings: np.ndarray | None = None

    def fit(self, chunks: list[dict[str, Any]]) -> None:
        self.chunks = list(chunks)
        if not self.chunks:
            self._embeddings = None
            return
        texts = [c["text"] for c in self.chunks]
        self._embeddings = self._model.encode(texts, normalize_embeddings=True)

    def retrieve(
        self,
        query: str,
        top_k: int = 4,
        subject: str | None = None,
        doc: str | None = None,
    ) -> list[dict[str, Any]]:
        if not query or not query.strip() or not self.chunks or self._embeddings is None:
            return []
        norm_subject = subject.strip().lower() if subject else None
        norm_doc = doc.strip().lower() if doc else None
        candidate_indices = [
            idx
            for idx, chunk in enumerate(self.chunks)
            if (not norm_subject or chunk.get("subject", "").lower() == norm_subject)
            and (not norm_doc or chunk.get("doc", "").lower() == norm_doc)
        ]
        if not candidate_indices:
            return []
        q_emb = self._model.encode([query], normalize_embeddings=True)[0]
        scores = self._embeddings[candidate_indices] @ q_emb
        k = max(1, min(top_k, len(candidate_indices)))
        top_order = np.argsort(scores)[::-1][:k]
        return [
            {
                "rank": rank,
                "chunk_id": self.chunks[candidate_indices[i]]["chunk_id"],
                "doc": self.chunks[candidate_indices[i]]["doc"],
                "page": int(self.chunks[candidate_indices[i]]["page"]),
                "subject": self.chunks[candidate_indices[i]]["subject"],
                "text": self.chunks[candidate_indices[i]]["text"],
                "score": round(float(scores[i]), 4),
            }
            for rank, i in enumerate(top_order, start=1)
        ]


def build_retriever(backend: str = "tfidf") -> BaseRetriever:
    normalized = backend.strip().lower()
    if normalized in {"tfidf", "default", ""}:
        return TfidfRetriever()
    if normalized in {"sentence-transformers", "st", "dense"}:
        return SentenceTransformerRetriever()
    raise ValueError(f"Unsupported retriever backend: '{backend}'. Use 'tfidf' or 'sentence-transformers'.")
