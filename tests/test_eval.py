"""Phase 8 tests - golden set shape and recorded regression metrics."""

from __future__ import annotations

import json
from collections import Counter

import pytest

from eval.run_eval import RESULTS_DIR, load_questions


def test_golden_set_has_expected_mix() -> None:
    entries = load_questions()
    kinds = Counter(entry["type"] for entry in entries)
    assert len(entries) == 40
    assert kinds == {"factual": 31, "refusal": 6, "pii": 3}
    assert len({entry["id"] for entry in entries}) == 40
    assert all(entry["question"].strip() for entry in entries)


def test_recorded_metrics_meet_gates() -> None:
    results = sorted(RESULTS_DIR.glob("*.json")) if RESULTS_DIR.exists() else []
    if not results:
        pytest.skip("run `python -m eval.run_eval` first")
    summary = json.loads(results[-1].read_text(encoding="utf-8"))["summary"]
    assert summary["citation_accuracy"] >= 0.95
    assert summary["retrieval_hit_at_6"] >= 0.90
    assert summary["refusal_precision"] >= 0.90
    assert summary["sentence_compliance"] == 1.0
    assert summary["pii_leaks"] == 0
    assert summary["performance_claims"] == 0
