"""Evaluate CSIT Study Assistant across 36 labeled questions and sweep refusal threshold."""

from __future__ import annotations

import json
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.answer import generate_answer
from app.config import Settings, load_settings
from app.ingest import ingest_samples, load_store
from app.retrieve import build_retriever

QUESTIONS_PATH = ROOT_DIR / "eval" / "questions.jsonl"
RESULTS_JSON = ROOT_DIR / "eval" / "results.json"
RESULTS_TXT = ROOT_DIR / "eval" / "results.txt"

SWEEP_THRESHOLDS = [0.06, 0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20, 0.22, 0.25]


def load_questions(path: Path = QUESTIONS_PATH) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    return items


def _prepare_eval_store(base_settings: Settings) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build a fresh deterministic index from samples/ in a temp directory."""
    with tempfile.TemporaryDirectory(prefix="csit_eval_") as tmp:
        eval_settings = replace(
            base_settings,
            data_dir=Path(tmp),
            llm_mode="extractive",
            retriever_backend="tfidf",
        )
        ingest_samples(eval_settings, force_rebuild=True)
        return load_store(eval_settings)


def evaluate_at_threshold(
    questions: list[dict[str, Any]],
    retriever: Any,
    settings: Settings,
    threshold: float,
    include_details: bool = False,
) -> dict[str, Any]:
    in_scope_total = 0
    oos_total = 0
    in_scope_answered = 0
    in_scope_hits = 0
    citation_hits = 0
    false_refusals = 0
    oos_refused = 0
    invalid_citations = 0
    details: list[dict[str, Any]] = []

    for item in questions:
        retrieved = retriever.retrieve(
            query=item["question"],
            top_k=settings.default_top_k,
            subject=item.get("subject"),
        )
        res = generate_answer(
            question=item["question"],
            retrieved_chunks=retrieved,
            settings=settings,
            threshold=threshold,
        )
        invalid_citations += len(res.get("invalid_citations", []))

        if item["expect_refusal"]:
            oos_total += 1
            passed = bool(res["refused"])
            if passed:
                oos_refused += 1
            row = {
                "id": item["id"],
                "expect_refusal": True,
                "refused": res["refused"],
                "best_score": res["best_score"],
                "passed": passed,
                "question": item["question"],
            }
        else:
            in_scope_total += 1
            exp_doc = item["expected_doc"]
            exp_page = int(item["expected_page"])
            key_terms = [k.lower() for k in item.get("key_terms", [])]

            if res["refused"]:
                false_refusals += 1
                cited_match = False
                term_hit = False
                term_recall = 0.0
            else:
                in_scope_answered += 1
                cited_pairs = {(c["doc"], int(c["page"])) for c in res["citations"]}
                cited_match = (exp_doc, exp_page) in cited_pairs
                if cited_match:
                    citation_hits += 1

                answer_lc = res["answer"].lower()
                matched_terms = [t for t in key_terms if t in answer_lc]
                term_recall = len(matched_terms) / len(key_terms) if key_terms else 1.0
                # Count as a content hit when at least half of key terms appear in the cited answer.
                term_hit = term_recall >= 0.5
                if term_hit:
                    in_scope_hits += 1

            row = {
                "id": item["id"],
                "expect_refusal": False,
                "refused": res["refused"],
                "best_score": res["best_score"],
                "expected": f"[{exp_doc}, p.{exp_page}]",
                "citations": [c["tag"] for c in res["citations"]],
                "citation_match": cited_match,
                "term_recall": round(term_recall, 3),
                "term_hit": term_hit,
                "passed": (not res["refused"]) and cited_match and term_hit,
                "question": item["question"],
            }

        if include_details:
            details.append(row)

    citation_accuracy = citation_hits / in_scope_answered if in_scope_answered else 0.0
    answer_hit_rate = in_scope_hits / in_scope_total if in_scope_total else 0.0
    oos_refusal_recall = oos_refused / oos_total if oos_total else 0.0
    false_refusal_rate = false_refusals / in_scope_total if in_scope_total else 0.0
    # Balanced selection metric prioritizing zero hallucinated citations & high accuracy/refusal.
    f1_like = (
        2 * answer_hit_rate * oos_refusal_recall / (answer_hit_rate + oos_refusal_recall)
        if (answer_hit_rate + oos_refusal_recall) > 0
        else 0.0
    )

    summary = {
        "threshold": threshold,
        "total_questions": len(questions),
        "in_scope_total": in_scope_total,
        "oos_total": oos_total,
        "in_scope_answered": in_scope_answered,
        "in_scope_hits": in_scope_hits,
        "citation_hits": citation_hits,
        "false_refusals": false_refusals,
        "oos_refused": oos_refused,
        "citation_accuracy": round(citation_accuracy, 4),
        "in_scope_answer_hit_rate": round(answer_hit_rate, 4),
        "oos_refusal_recall": round(oos_refusal_recall, 4),
        "false_refusal_rate": round(false_refusal_rate, 4),
        "invalid_citation_count": invalid_citations,
        "harmonic_score": round(f1_like, 4),
    }
    if include_details:
        summary["details"] = details
    return summary


def format_report(payload: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append("CSIT Study Assistant - Evaluation Report")
    lines.append("=" * 60)
    lines.append(f"Retriever backend : {payload['retriever_backend']}")
    lines.append(f"Answer mode       : {payload['answer_mode']}")
    lines.append(f"Corpus            : {payload['corpus_summary']}")
    lines.append(f"Questions         : {payload['active']['total_questions']} "
                 f"({payload['active']['in_scope_total']} in-scope, "
                 f"{payload['active']['oos_total']} out-of-scope)")
    lines.append(f"Score distribution: in-scope min={payload['score_stats']['in_scope_min']:.4f} "
                 f"median={payload['score_stats']['in_scope_median']:.4f} "
                 f"max={payload['score_stats']['in_scope_max']:.4f}")
    lines.append(f"                    out-of-scope min={payload['score_stats']['oos_min']:.4f} "
                 f"median={payload['score_stats']['oos_median']:.4f} "
                 f"max={payload['score_stats']['oos_max']:.4f}")
    lines.append("")
    lines.append(f"Active Threshold ({payload['active']['threshold']:.2f})")
    lines.append("-" * 60)
    a = payload["active"]
    lines.append(f"  Citation accuracy (answered in-scope) : {a['citation_hits']}/{a['in_scope_answered']} ({a['citation_accuracy']*100:.1f}%)")
    lines.append(f"  In-scope answer hit rate              : {a['in_scope_hits']}/{a['in_scope_total']} ({a['in_scope_answer_hit_rate']*100:.1f}%)")
    lines.append(f"  Out-of-scope refusal recall           : {a['oos_refused']}/{a['oos_total']} ({a['oos_refusal_recall']*100:.1f}%)")
    lines.append(f"  False refusal rate                    : {a['false_refusals']}/{a['in_scope_total']} ({a['false_refusal_rate']*100:.1f}%)")
    lines.append(f"  Invalid/hallucinated citations        : {a['invalid_citation_count']}")
    lines.append("")
    lines.append("Threshold Sweep")
    lines.append("-" * 60)
    lines.append(
        f"{'Thr':>5} | {'AnsHit':>7} | {'CitAcc':>7} | {'OOSRef':>7} | {'FalseR':>7} | {'InvCit':>6} | {'Harm':>6}"
    )
    lines.append("-" * 60)
    for row in payload["sweep"]:
        lines.append(
            f"{row['threshold']:>5.2f} | "
            f"{row['in_scope_answer_hit_rate']*100:>6.1f}% | "
            f"{row['citation_accuracy']*100:>6.1f}% | "
            f"{row['oos_refusal_recall']*100:>6.1f}% | "
            f"{row['false_refusal_rate']*100:>6.1f}% | "
            f"{row['invalid_citation_count']:>6d} | "
            f"{row['harmonic_score']:>6.3f}"
        )

    failures = [d for d in a["details"] if not d["passed"]]
    lines.append("")
    lines.append(f"Failures / Misses at threshold={a['threshold']:.2f}: {len(failures)}")
    for d in failures:
        if d["expect_refusal"]:
            lines.append(f"  - [{d['id']}] OOS NOT refused (score={d['best_score']:.4f}): {d['question']}")
        else:
            lines.append(
                f"  - [{d['id']}] refused={d['refused']} score={d['best_score']:.4f} "
                f"expected={d['expected']} got={d['citations']} term_recall={d['term_recall']}: {d['question']}"
            )
    return "\n".join(lines) + "\n"


def run_evaluation(write_outputs: bool = True) -> dict[str, Any]:
    base_settings = load_settings()
    eval_settings = replace(base_settings, llm_mode="extractive", retriever_backend="tfidf")
    chunks, manifest = _prepare_eval_store(eval_settings)

    retriever = build_retriever("tfidf")
    retriever.fit(chunks)
    questions = load_questions()

    in_scores: list[float] = []
    oos_scores: list[float] = []
    for q in questions:
        hits = retriever.retrieve(q["question"], top_k=1, subject=q.get("subject"))
        top_score = float(hits[0]["score"]) if hits else 0.0
        if q["expect_refusal"]:
            oos_scores.append(top_score)
        else:
            in_scores.append(top_score)

    in_scores.sort()
    oos_scores.sort()

    def _median(vals: list[float]) -> float:
        n = len(vals)
        if n == 0:
            return 0.0
        mid = n // 2
        return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2.0

    sweep = [
        evaluate_at_threshold(questions, retriever, eval_settings, thr, include_details=False)
        for thr in SWEEP_THRESHOLDS
    ]
    best_sweep = max(sweep, key=lambda r: (r["harmonic_score"], r["citation_accuracy"], -r["false_refusal_rate"]))
    active = evaluate_at_threshold(
        questions,
        retriever,
        eval_settings,
        eval_settings.refusal_threshold,
        include_details=True,
    )

    payload = {
        "retriever_backend": retriever.backend_name,
        "answer_mode": "extractive",
        "corpus_summary": (
            f"{manifest['total_docs']} docs, {manifest['total_pages']} pages, "
            f"{manifest['total_chunks']} chunks"
        ),
        "score_stats": {
            "in_scope_min": round(min(in_scores), 4),
            "in_scope_median": round(_median(in_scores), 4),
            "in_scope_max": round(max(in_scores), 4),
            "oos_min": round(min(oos_scores), 4),
            "oos_median": round(_median(oos_scores), 4),
            "oos_max": round(max(oos_scores), 4),
        },
        "recommended_threshold": best_sweep["threshold"],
        "active": active,
        "sweep": sweep,
    }

    if write_outputs:
        RESULTS_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        RESULTS_TXT.write_text(format_report(payload), encoding="utf-8")

    return payload


if __name__ == "__main__":
    result = run_evaluation(write_outputs=True)
    print(format_report(result))
