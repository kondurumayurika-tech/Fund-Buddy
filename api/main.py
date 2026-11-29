"""Phase 6 - HTTP surface for the facts-only FAQ assistant."""

from __future__ import annotations

import hashlib
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from api.guardrails import classify
from envconfig import configured, load_env
from generation.answerer import Answer, MissingAPIKey, answer
from retrieval.retriever import Hit, get_collection, retrieve_with_reason

ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = ROOT / "config" / "corpus.yaml"
WEB_DIR = ROOT / "web"
load_env()

log = logging.getLogger("api.main")

# Module-level hooks make the endpoints testable without a model or Groq key.
answer_fn: Callable[..., Answer] = answer
retriever_fn: Callable[[str], tuple[list[Hit], str]] = retrieve_with_reason

app = FastAPI(title="Mutual Fund FAQ Assistant", version="1.0")


class ChatRequest(BaseModel):
    question: str

    @field_validator("question")
    @classmethod
    def non_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question must not be blank")
        return value


class ChatResponse(BaseModel):
    answer: str
    citation_url: str
    refused: bool
    reason: str
    last_updated: str
    confidence: float
    source_heading: str = ""


@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={"detail": "Question must be 1-500 non-blank characters."},
    )


@app.get("/api/health")
def health() -> dict[str, Any]:
    try:
        count = get_collection().count()
    except Exception:
        count = -1
    return {
        "status": "ok" if count >= 0 else "degraded",
        "chunk_count": count,
        "collection": "mf_faq_chunks",
        "embedding_model": "all-MiniLM-L6-v2",
        "generation_configured": configured(),
    }


@app.get("/api/corpus")
def corpus() -> dict[str, Any]:
    entries = yaml.safe_load(CORPUS_PATH.read_text(encoding="utf-8"))["corpus"]
    return {
        "pages": [
            {
                "id": entry["id"],
                "scheme": entry["scheme"],
                "category": entry["category"],
                "url": entry["url"],
            }
            for entry in entries
        ]
    }


@app.post("/api/chat", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    question = payload.question
    if len(question) > 500:
        raise HTTPException(status_code=400, detail="Question must be at most 500 characters.")

    started = time.perf_counter()
    classification = classify(question)
    pii = classification.kind == "pii"
    captured: dict[str, float | None] = {"top_score": None}

    def tracked_retriever(text: str) -> tuple[list[Hit], str]:
        hits, reason = retriever_fn(text)
        captured["top_score"] = hits[0].score if hits else None
        return hits, reason

    try:
        result = answer_fn(question, retriever=tracked_retriever)
    except (MissingAPIKey, httpx.HTTPError, RuntimeError):
        log.warning("chat provider_error duration=%.3fs", time.perf_counter() - started)
        raise HTTPException(
            status_code=503,
            detail="Answer provider is unavailable. Please try again shortly.",
        ) from None

    question_hash = "" if pii else hashlib.sha1(question.encode()).hexdigest()[:12]
    log.info(
        "chat hash=%s refused=%s reason=%s top_score=%s duration=%.3fs",
        question_hash or "-",
        result.refused,
        result.reason or "-",
        captured["top_score"] if captured["top_score"] is not None else "-",
        time.perf_counter() - started,
    )

    return ChatResponse(
        answer=result.text,
        citation_url=result.citation_url,
        refused=result.refused,
        reason=result.reason,
        last_updated=result.last_updated,
        confidence=result.confidence,
        source_heading=result.source_heading,
    )


if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
