"""Regression check ensuring the 36-question eval meets quality floors."""

from __future__ import annotations

from eval.run_eval import run_evaluation


def test_eval_regression_thresholds() -> None:
    report = run_evaluation(write_outputs=False)
    active = report["active"]

    assert active["total_questions"] == 36
    assert active["in_scope_total"] == 24
    assert active["oos_total"] == 12
    assert active["invalid_citation_count"] == 0
    assert active["citation_accuracy"] >= 0.95
    assert active["in_scope_answer_hit_rate"] >= 0.80
    assert active["oos_refusal_recall"] >= 0.85
    assert active["false_refusal_rate"] <= 0.10
