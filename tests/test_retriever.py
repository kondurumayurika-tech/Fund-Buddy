"""Phase 4 tests - filter/dedupe logic offline, live index behind an opt-in flag."""

from __future__ import annotations

import os
import time

import pytest

from retrieval.eval import EVAL_QUESTIONS, run_eval
from retrieval.retriever import Hit, detect_filter, load_config, post_filter, retrieve

CONFIG = load_config()


def _hit(scheme: str, heading: str, score: float) -> Hit:
    return Hit(
        chunk_id=f"{scheme}-{heading}",
        text=f"{scheme} > {heading}",
        score=score,
        url="https://groww.in/mutual-funds/test",
        heading=heading,
        scheme=scheme,
        fetched_at="2026-11-29T06:04:55+00:00",
    )


def test_config_tuning_is_explicit() -> None:
    settings = CONFIG["retrieval"]
    assert settings == {
        "top_k": 12,
        "top_n": 6,
        "score_floor": 0.25,
        "max_per_heading": 2,
    }


def test_filter_detects_one_approved_scheme() -> None:
    ids, reason = detect_filter("Expense ratio of HDFC Large Cap Fund?", CONFIG)
    assert ids == {"hdfc-large-cap-regular", "hdfc-large-cap-direct"}
    assert reason == ""


def test_filter_detects_aliases() -> None:
    ids, _ = detect_filter("What is the minimum investment for HDFC Equity Fund?", CONFIG)
    assert ids == {"hdfc-flexi-cap-regular", "hdfc-flexi-cap-direct"}

    ids, _ = detect_filter("ELSS lock-in period", CONFIG)
    assert ids == {"hdfc-elss-regular", "hdfc-elss-direct"}


def test_generic_question_searches_all_pages() -> None:
    ids, reason = detect_filter("expense ratio?", CONFIG)
    assert ids is None
    assert reason == ""


def test_other_fund_houses_are_out_of_scope() -> None:
    ids, reason = detect_filter("SBI Bluechip expense ratio", CONFIG)
    assert ids is None
    assert reason == "out_of_scope"


def test_post_filter_applies_floor_and_heading_cap() -> None:
    hits = [
        _hit("A", "Key facts", 0.9),
        _hit("A", "Key facts", 0.8),
        _hit("A", "Key facts", 0.7),  # third Key facts for A -> dropped
        _hit("B", "Key facts", 0.6),
        _hit("A", "Exit load", 0.2),  # below floor -> dropped
    ]
    kept = post_filter(hits, floor=0.25, max_per_heading=2)
    assert [hit.score for hit in kept] == [0.9, 0.8, 0.6]


@pytest.mark.skipif(
    os.getenv("RUN_MODEL_TESTS") != "1",
    reason="set RUN_MODEL_TESTS=1 to query the built Chroma index",
)
def test_30_question_eval_meets_target() -> None:
    assert len(EVAL_QUESTIONS) == 30
    assert run_eval() >= 0.9


@pytest.mark.skipif(
    os.getenv("RUN_MODEL_TESTS") != "1",
    reason="set RUN_MODEL_TESTS=1 to query the built Chroma index",
)
def test_ambiguous_and_out_of_scope_questions() -> None:
    hits = retrieve("expense ratio?")
    assert len({hit.scheme for hit in hits}) >= 2
    assert all(hit.url.startswith("https://groww.in/") for hit in hits)

    assert retrieve("SBI Bluechip expense ratio") == []


@pytest.mark.skipif(
    os.getenv("RUN_MODEL_TESTS") != "1",
    reason="set RUN_MODEL_TESTS=1 to query the built Chroma index",
)
def test_warm_retrieval_is_under_300ms_p95() -> None:
    retrieve("expense ratio of HDFC Flexi Cap Fund")  # warm up
    durations = []
    for _ in range(12):
        started = time.perf_counter()
        retrieve("expense ratio of HDFC Flexi Cap Fund")
        durations.append(time.perf_counter() - started)
    p95 = sorted(durations)[int(0.95 * len(durations)) - 1]
    assert p95 < 0.3, f"p95 was {p95:.3f}s"
