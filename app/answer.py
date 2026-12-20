"""Refusal gate, grounded answer synthesis, and citation post-checking."""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.config import Settings

REFUSAL_MESSAGE = "Not found in the provided course material."

# Matches inline citations formatted like [OS_Notes_Sample.pdf, p.3]
CITATION_PATTERN = re.compile(r"\[([^,\[\]]+?),\s*p\.(\d+)\]")

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "in", "on", "at", "of", "for", "to", "from", "by", "with", "about",
    "what", "which", "who", "whom", "whose", "where", "when", "why", "how",
    "does", "do", "did", "can", "could", "should", "would", "will", "shall",
    "and", "or", "but", "if", "then", "than", "that", "this", "these", "those",
    "it", "its", "their", "they", "them", "you", "your", "me", "my", "explain",
    "define", "describe", "difference", "between", "list", "name", "give",
    "tell", "mean", "meaning", "vs", "versus", "used", "use", "using", "many",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9+]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


def _strip_pdf_boilerplate(text: str) -> str:
    """Remove running headers/footers extracted from sample PDFs before sentence splitting."""
    cleaned = re.sub(
        r"Original self-authored sample notes \(non-copyrighted demonstration corpus\)\.",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"CSIT [A-Za-z ]+ - Sample Notes\s*\|\s*Page \d+ of \d+",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def verify_citations(
    answer: str,
    retrieved_chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Verify every [doc, p.N] tag in `answer` belongs to the retrieved chunk set.

    Any citation not found in `retrieved_chunks` is stripped from the answer and
    reported in `invalid_citations` so hallucinated page references can never leak.
    """
    allowed = {(chunk["doc"], int(chunk["page"])) for chunk in retrieved_chunks}
    valid_seen: dict[tuple[str, int], dict[str, Any]] = {}
    invalid_found: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        doc = match.group(1).strip()
        page = int(match.group(2))
        tag = f"[{doc}, p.{page}]"
        if (doc, page) in allowed:
            if (doc, page) not in valid_seen:
                # Preserve representative metadata from the best matching chunk.
                source_chunk = next(
                    c for c in retrieved_chunks if c["doc"] == doc and int(c["page"]) == page
                )
                valid_seen[(doc, page)] = {
                    "doc": doc,
                    "page": page,
                    "subject": source_chunk.get("subject", "General"),
                    "chunk_id": source_chunk["chunk_id"],
                    "tag": tag,
                }
            return tag
        invalid_found.append(tag)
        return ""

    cleaned = CITATION_PATTERN.sub(_replace, answer)
    # Collapse double spaces or orphan spaces before punctuation left by stripped tags.
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r" +([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()

    warnings: list[str] = []
    if invalid_found:
        unique_invalid = ", ".join(dict.fromkeys(invalid_found))
        warnings.append(
            f"Removed unverified citation(s) not present in retrieved chunks: {unique_invalid}"
        )

    return {
        "clean_answer": cleaned,
        "valid_citations": list(valid_seen.values()),
        "invalid_citations": invalid_found,
        "warnings": warnings,
    }


def _extractive_synthesize(
    question: str,
    retrieved_chunks: list[dict[str, Any]],
    max_sentences: int = 3,
) -> str:
    """Select the highest-overlap sentences from retrieved chunks and cite exact pages."""
    q_tokens = set(_tokenize(question))
    scored_sentences: list[tuple[float, int, str, str, int]] = []
    seen_norm: set[str] = set()
    seq = 0

    for chunk in retrieved_chunks:
        body = _strip_pdf_boilerplate(chunk["text"])
        sentences = re.split(r"(?<=[.!?])\s+", body)
        for sent in sentences:
            sent = sent.strip()
            # Skip short fragments or bare heading lines
            if len(sent) < 28:
                continue
            norm = re.sub(r"\W+", "", sent.lower())
            if norm in seen_norm:
                continue
            seen_norm.add(norm)

            s_tokens = set(_tokenize(sent))
            if not s_tokens:
                continue

            overlap = len(q_tokens & s_tokens)
            q_cov = overlap / max(len(q_tokens), 1)
            # Combine lexical overlap, query coverage, and retriever chunk score.
            score = (0.55 * q_cov) + (0.45 * float(chunk["score"]))
            if overlap > 0:
                score += 0.15
            # Light preference for crisp, self-contained definitions over clipped tails.
            if sent.endswith("."):
                score += 0.03
            scored_sentences.append((score, seq, sent, chunk["doc"], int(chunk["page"])))
            seq += 1

    if not scored_sentences:
        top = retrieved_chunks[0]
        snippet = _strip_pdf_boilerplate(top["text"])[:280].rstrip()
        return f"{snippet} [{top['doc']}, p.{top['page']}]"

    scored_sentences.sort(key=lambda item: (-item[0], item[1]))
    chosen = scored_sentences[:max_sentences]

    # Prefer at least one sentence from the highest-ranked chunk for strong citation fidelity.
    top_doc, top_page = retrieved_chunks[0]["doc"], int(retrieved_chunks[0]["page"])
    if not any(item[3] == top_doc and item[4] == top_page for item in chosen):
        top_candidate = next(
            (item for item in scored_sentences if item[3] == top_doc and item[4] == top_page),
            None,
        )
        if top_candidate is not None:
            chosen = [top_candidate, *chosen[: max_sentences - 1]]

    lines = [f"{sent} [{doc}, p.{page}]" for _, _, sent, doc, page in chosen]
    return "\n\n".join(lines)


def _build_llm_messages(question: str, retrieved_chunks: list[dict[str, Any]]) -> list[dict[str, str]]:
    context_blocks = [
        f"Source [{c['doc']}, p.{c['page']}] (score={c['score']}):\n{c['text']}"
        for c in retrieved_chunks
    ]
    system_prompt = (
        "You are a strict CSIT course-notes study assistant. Answer the student's question "
        "ONLY using the provided source excerpts. Cite every factual claim inline using the "
        "exact format [doc, p.N]. If the excerpts do not answer the question, respond exactly "
        f'with: "{REFUSAL_MESSAGE}"'
    )
    user_prompt = f"Sources:\n\n" + "\n\n".join(context_blocks) + f"\n\nQuestion: {question}"
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _call_ollama(question: str, retrieved_chunks: list[dict[str, Any]], settings: Settings) -> str:
    url = f"{settings.ollama_base_url}/api/chat"
    payload = {
        "model": settings.ollama_model,
        "messages": _build_llm_messages(question, retrieved_chunks),
        "stream": False,
        "options": {"temperature": 0.1},
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return data["message"]["content"].strip()


def _call_openai_compat(question: str, retrieved_chunks: list[dict[str, Any]], settings: Settings) -> str:
    url = f"{settings.openai_base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.openai_api_key:
        headers["Authorization"] = f"Bearer {settings.openai_api_key}"
    payload = {
        "model": settings.openai_model,
        "messages": _build_llm_messages(question, retrieved_chunks),
        "temperature": 0.1,
    }
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def generate_answer(
    question: str,
    retrieved_chunks: list[dict[str, Any]],
    settings: Settings,
    threshold: float | None = None,
) -> dict[str, Any]:
    """Apply refusal gate, synthesize a grounded answer, and verify all citations."""
    active_threshold = settings.refusal_threshold if threshold is None else float(threshold)
    best_score = round(float(retrieved_chunks[0]["score"]), 4) if retrieved_chunks else 0.0

    if not retrieved_chunks or best_score < active_threshold:
        return {
            "answer": REFUSAL_MESSAGE,
            "refused": True,
            "citations": [],
            "sources": [],
            "best_score": best_score,
            "threshold": active_threshold,
            "warnings": [],
            "invalid_citations": [],
            "mode": settings.llm_mode,
        }

    warnings: list[str] = []
    mode_used = settings.llm_mode
    raw_answer: str

    if settings.llm_mode == "ollama":
        try:
            raw_answer = _call_ollama(question, retrieved_chunks, settings)
        except Exception as exc:
            warnings.append(
                f"Ollama endpoint unavailable ({exc}); fell back to deterministic extractive responder."
            )
            mode_used = "extractive-fallback"
            raw_answer = _extractive_synthesize(question, retrieved_chunks)
    elif settings.llm_mode == "openai":
        try:
            raw_answer = _call_openai_compat(question, retrieved_chunks, settings)
        except Exception as exc:
            warnings.append(
                f"OpenAI-compatible endpoint unavailable ({exc}); fell back to deterministic extractive responder."
            )
            mode_used = "extractive-fallback"
            raw_answer = _extractive_synthesize(question, retrieved_chunks)
    else:
        mode_used = "extractive"
        raw_answer = _extractive_synthesize(question, retrieved_chunks)

    # Check if an LLM explicitly returned the refusal phrase.
    if raw_answer.strip().lower().startswith(REFUSAL_MESSAGE.lower().rstrip(".")):
        return {
            "answer": REFUSAL_MESSAGE,
            "refused": True,
            "citations": [],
            "sources": [],
            "best_score": best_score,
            "threshold": active_threshold,
            "warnings": warnings,
            "invalid_citations": [],
            "mode": mode_used,
        }

    check = verify_citations(raw_answer, retrieved_chunks)
    warnings.extend(check["warnings"])

    if not check["clean_answer"].strip():
        return {
            "answer": REFUSAL_MESSAGE,
            "refused": True,
            "citations": [],
            "sources": [],
            "best_score": best_score,
            "threshold": active_threshold,
            "warnings": warnings,
            "invalid_citations": check["invalid_citations"],
            "mode": mode_used,
        }

    return {
        "answer": check["clean_answer"],
        "refused": False,
        "citations": check["valid_citations"],
        "sources": retrieved_chunks,
        "best_score": best_score,
        "threshold": active_threshold,
        "warnings": warnings,
        "invalid_citations": check["invalid_citations"],
        "mode": mode_used,
    }
