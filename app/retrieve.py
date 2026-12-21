"""TF-IDF (word + char_wb) cosine retriever with optional subject/document filters.

Includes a clean extension hook for SentenceTransformers without making heavy
deep-learning packages a required dependency.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Protocol

try:
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel

    _HAS_SKLEARN = True
except ImportError:
    np = None  # type: ignore[assignment]
    TfidfVectorizer = None  # type: ignore[assignment]
    linear_kernel = None  # type: ignore[assignment]
    _HAS_SKLEARN = False

_ENGLISH_STOP_WORDS = frozenset({
    "a", "about", "above", "across", "after", "afterwards", "again", "against", "all",
    "almost", "alone", "along", "already", "also", "although", "always", "am", "among",
    "amongst", "amoungst", "amount", "an", "and", "another", "any", "anyhow", "anyone",
    "anything", "anyway", "anywhere", "are", "around", "as", "at", "back", "be", "became",
    "because", "become", "becomes", "becoming", "been", "before", "beforehand", "behind",
    "being", "below", "beside", "besides", "between", "beyond", "bill", "both", "bottom",
    "but", "by", "call", "can", "cannot", "cant", "co", "con", "could", "couldnt", "cry",
    "de", "describe", "detail", "do", "done", "down", "due", "during", "each", "eg",
    "eight", "either", "eleven", "else", "elsewhere", "empty", "enough", "etc", "even",
    "ever", "every", "everyone", "everything", "everywhere", "except", "few", "fifteen",
    "fifty", "fill", "find", "fire", "first", "five", "for", "former", "formerly", "forty",
    "found", "four", "from", "front", "full", "further", "get", "give", "go", "had",
    "has", "hasnt", "have", "he", "hence", "her", "here", "hereafter", "hereby", "herein",
    "hereupon", "hers", "herself", "him", "himself", "his", "how", "however", "hundred",
    "i", "ie", "if", "in", "inc", "indeed", "interest", "into", "is", "it", "its", "itself",
    "keep", "last", "latter", "latterly", "least", "less", "ltd", "made", "many", "may",
    "me", "meanwhile", "might", "mill", "mine", "more", "moreover", "most", "mostly",
    "move", "much", "must", "my", "myself", "name", "namely", "neither", "never",
    "nevertheless", "next", "nine", "no", "nobody", "none", "noone", "nor", "not",
    "nothing", "now", "nowhere", "of", "off", "often", "on", "once", "one", "only",
    "onto", "or", "other", "others", "otherwise", "our", "ours", "ourselves", "out",
    "over", "own", "part", "per", "perhaps", "please", "put", "rather", "re", "same",
    "see", "seem", "seemed", "seeming", "seems", "serious", "several", "she", "should",
    "show", "side", "since", "sincere", "six", "sixty", "so", "some", "somehow",
    "someone", "something", "sometime", "sometimes", "somewhere", "still", "such",
    "system", "take", "ten", "than", "that", "the", "their", "them", "themselves",
    "then", "thence", "there", "thereafter", "thereby", "therefore", "therein",
    "thereupon", "these", "they", "thick", "thin", "third", "this", "those", "though",
    "three", "through", "throughout", "thru", "thus", "to", "together", "too", "top",
    "toward", "towards", "twelve", "twenty", "two", "un", "under", "until", "up", "upon",
    "us", "very", "via", "was", "we", "well", "were", "what", "whatever", "when",
    "whence", "whenever", "where", "whereafter", "whereas", "whereby", "wherein",
    "whereupon", "wherever", "whether", "which", "while", "whither", "who", "whoever",
    "whole", "whom", "whose", "why", "will", "with", "within", "without", "would",
    "yet", "you", "your", "yours", "yourself", "yourselves",
})
_TOKEN_RE = re.compile(r"(?u)\b\w\w+\b")


class _PureTfidfVectorizer:
    """Lightweight pure-Python TF-IDF vectorizer matching scikit-learn defaults."""

    def __init__(self, *, analyzer: str = "word", ngram_range: tuple[int, int] = (1, 1), stop_words: str | None = None) -> None:
        self.analyzer = analyzer
        self.ngram_range = ngram_range
        self.stop_words = stop_words
        self.idf: dict[str, float] = {}

    def _tokenize(self, text: str) -> list[str]:
        lowered = text.lower()
        lo, hi = self.ngram_range
        if self.analyzer == "char_wb":
            grams: list[str] = []
            for word in lowered.split():
                padded = f" {word} "
                n_chars = len(padded)
                for n in range(lo, hi + 1):
                    if n_chars >= n:
                        for i in range(n_chars - n + 1):
                            grams.append(padded[i : i + n])
            return grams

        tokens = _TOKEN_RE.findall(lowered)
        if self.stop_words == "english":
            tokens = [t for t in tokens if t not in _ENGLISH_STOP_WORDS]
        grams = []
        n_toks = len(tokens)
        for n in range(lo, hi + 1):
            if n == 1:
                grams.extend(tokens)
            elif n_toks >= n:
                for i in range(n_toks - n + 1):
                    grams.append(" ".join(tokens[i : i + n]))
        return grams

    def _vectorize(self, counts: Counter[str]) -> dict[str, float]:
        vec: dict[str, float] = {}
        sq_norm = 0.0
        for term, cnt in counts.items():
            idf = self.idf.get(term)
            if idf is None:
                continue
            val = (1.0 + math.log(cnt)) * idf
            vec[term] = val
            sq_norm += val * val
        if sq_norm > 0.0:
            inv_norm = 1.0 / math.sqrt(sq_norm)
            for term in vec:
                vec[term] *= inv_norm
        return vec

    def fit_transform(self, texts: list[str]) -> list[dict[str, float]]:
        n_docs = len(texts)
        doc_counts: list[Counter[str]] = []
        df: Counter[str] = Counter()
        for text in texts:
            c = Counter(self._tokenize(text))
            doc_counts.append(c)
            df.update(c.keys())
        self.idf = {term: math.log((1.0 + n_docs) / (1.0 + freq)) + 1.0 for term, freq in df.items()}
        return [self._vectorize(c) for c in doc_counts]

    def transform(self, texts: list[str]) -> list[dict[str, float]]:
        return [self._vectorize(Counter(self._tokenize(t))) for t in texts]


def _sparse_dot(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(val * b.get(term, 0.0) for term, val in a.items())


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
        if _HAS_SKLEARN:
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
        else:
            self._word_vec = _PureTfidfVectorizer(
                analyzer="word",
                ngram_range=(1, 2),
                stop_words="english",
            )
            self._char_vec = _PureTfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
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

        if _HAS_SKLEARN:
            word_scores_arr = linear_kernel(q_word, self._word_matrix[candidate_indices]).ravel()
            char_scores_arr = linear_kernel(q_char, self._char_matrix[candidate_indices]).ravel()
            blended_arr = self.word_weight * word_scores_arr + self.char_weight * char_scores_arr
            k = max(1, min(top_k, len(candidate_indices)))
            top_order = list(np.argsort(blended_arr)[::-1][:k])
            word_scores = [float(x) for x in word_scores_arr]
            char_scores = [float(x) for x in char_scores_arr]
            blended = [float(x) for x in blended_arr]
        else:
            qw = q_word[0]
            qc = q_char[0]
            word_scores = [_sparse_dot(qw, self._word_matrix[idx]) for idx in candidate_indices]
            char_scores = [_sparse_dot(qc, self._char_matrix[idx]) for idx in candidate_indices]
            blended = [
                self.word_weight * ws + self.char_weight * cs
                for ws, cs in zip(word_scores, char_scores)
            ]
            k = max(1, min(top_k, len(candidate_indices)))
            top_order = sorted(range(len(candidate_indices)), key=lambda i: blended[i], reverse=True)[:k]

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
