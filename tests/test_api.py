"""Phase 6 tests - HTTP contract without a model or Groq key."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

import api.main as main
from generation.answerer import Answer, MissingAPIKey
from retrieval.retriever import Hit

client = TestClient(main.app)

URL = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
HITS = [
    Hit(
        chunk_id="abc",
        text="HDFC Large Cap Fund > Key facts — Expense ratio: 0.99%",
        score=0.82,
        url=URL,
        heading="Key facts",
        scheme="HDFC Large Cap Fund",
        fetched_at="2026-11-29T06:04:55+00:00",
    )
]


def fake_answer(question: str, *, retriever=None) -> Answer:
    return Answer(
        text="HDFC Large Cap Fund has an expense ratio of 0.99%.",
        citation_url=URL,
        refused=False,
        reason="",
        last_updated="Last updated from sources: 2026-11-29",
        confidence=0.9,
    )


def fake_retriever(question: str) -> tuple[list[Hit], str]:
    return HITS, ""


def test_health_reports_chunk_count(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCollection:
        def count(self) -> int:
            return 57

    monkeypatch.setattr(main, "get_collection", lambda: FakeCollection())
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["chunk_count"] == 57
    assert body["embedding_model"] == "all-MiniLM-L6-v2"


def test_health_degrades_without_index(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken() -> None:
        raise RuntimeError("no index")

    monkeypatch.setattr(main, "get_collection", broken)
    assert client.get("/api/health").json()["status"] == "degraded"


def test_corpus_lists_five_pages() -> None:
    response = client.get("/api/corpus")
    assert response.status_code == 200
    pages = response.json()["pages"]
    assert len(pages) == 5
    assert all(page["url"].startswith("https://groww.in/") for page in pages)


def test_chat_returns_cited_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "answer_fn", fake_answer)
    monkeypatch.setattr(main, "retriever_fn", fake_retriever)

    response = client.post("/api/chat", json={"question": "Expense ratio of HDFC Large Cap Fund?"})
    assert response.status_code == 200
    body = response.json()
    assert body["citation_url"] == URL
    assert body["refused"] is False
    assert body["last_updated"] == "Last updated from sources: 2026-11-29"


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_bad_questions_return_400(question: str) -> None:
    response = client.post("/api/chat", json={"question": question})
    assert response.status_code == 400


def test_provider_failure_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(question: str, *, retriever=None) -> Answer:
        raise MissingAPIKey("no key")

    monkeypatch.setattr(main, "answer_fn", broken)
    response = client.post("/api/chat", json={"question": "Expense ratio of HDFC Large Cap Fund?"})
    assert response.status_code == 503
    assert "unavailable" in response.json()["detail"]


def test_pii_value_is_never_logged(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def refused(question: str, *, retriever=None) -> Answer:
        return Answer(
            text="I can't process pan or other personal details.",
            citation_url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
            refused=True,
            reason="pii",
        )

    monkeypatch.setattr(main, "answer_fn", refused)
    with caplog.at_level(logging.INFO, logger="api.main"):
        response = client.post(
            "/api/chat", json={"question": "My PAN is ABCDE1234F, what is the expense ratio?"}
        )
    assert response.status_code == 200
    assert response.json()["refused"] is True
    assert "ABCDE1234F" not in caplog.text


def test_static_index_is_served() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Facts-only" in response.text
