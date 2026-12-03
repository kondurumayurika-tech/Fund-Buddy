"""Phase 2 tests - chunk structure, metadata, and fact integrity."""

from __future__ import annotations

import json
import re

import pytest

from ingest.chunker import (
    ROOT,
    _split_section,
    approx_tokens,
    chunk_documents,
    load_documents,
)

CHUNKS = ROOT / "artifacts" / "processed" / "chunks.jsonl"


def chunks() -> list[dict]:
    if not CHUNKS.exists():
        pytest.skip("run `python -m ingest.chunker` first")
    return [
        json.loads(line)
        for line in CHUNKS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def test_chunk_count_is_within_budget() -> None:
    assert 40 <= len(chunks()) <= 120


def test_chunk_ids_are_stable_and_unique() -> None:
    all_chunks = chunks()
    ids = [chunk["chunk_id"] for chunk in all_chunks]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"[0-9a-f]{16}", chunk_id) for chunk_id in ids)

    rebuilt = chunk_documents(load_documents())
    assert [chunk.chunk_id for chunk in rebuilt] == ids


def test_every_chunk_has_complete_metadata() -> None:
    required = {
        "chunk_id",
        "url",
        "page_title",
        "scheme",
        "plan",
        "category",
        "heading",
        "content_type",
        "fetched_at",
        "embedding_model",
        "embedding_version",
    }
    for chunk in chunks():
        assert required <= set(chunk["metadata"]), chunk["chunk_id"]
        assert chunk["metadata"]["url"].startswith("https://")
        assert chunk["metadata"]["embedding_model"] == "all-MiniLM-L6-v2"
        assert chunk["text"].startswith(chunk["scheme"])
        assert chunk["token_count"] == approx_tokens(chunk["text"])


def test_chunks_respect_token_budget() -> None:
    for chunk in chunks():
        assert chunk["token_count"] <= 650, chunk["chunk_id"]


def test_fact_pairs_are_never_split() -> None:
    scheme_categories = {"Large Cap", "Flexi Cap", "ELSS", "Mid Cap"}
    facts = [
        chunk
        for chunk in chunks()
        if chunk["content_type"] == "fact" and chunk["category"] in scheme_categories
    ]
    assert len(facts) == 8  # one per Regular/Direct scheme page

    for chunk in facts:
        assert "Expense ratio:" in chunk["body"]
        assert "Exit load:" in chunk["body"]
        assert "Benchmark:" in chunk["body"]
        assert "Minimum SIP:" in chunk["body"]


def test_elss_fact_chunk_carries_lock_in() -> None:
    elss = [
        chunk
        for chunk in chunks()
        if "ELSS" in chunk["scheme"] and chunk["content_type"] == "fact"
    ]
    assert len(elss) == 2
    assert all("Lock-in: 3 years" in chunk["body"] for chunk in elss)


def test_long_section_split_keeps_overlap() -> None:
    body = "\n".join(f"line {index} " + "x" * 120 for index in range(30))
    pieces = _split_section(body, target=200, overlap=50)
    assert len(pieces) > 1
    previous = pieces[0].splitlines()
    following = pieces[1].splitlines()
    assert following[0] in previous[-10:]
