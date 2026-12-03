"""Stage 4 - RETRIEVAL from the frozen Chroma index.

The question is embedded with the same model used at index time, filtered to
the approved schemes mentioned in the question, scored with Chroma cosine
distance, then thresholded and deduplicated before being handed to generation.

No chunk is invented here: every Hit carries the source URL and fetched_at
timestamp needed for the answer's citation.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ingest.embedder import CHROMA_DIR, COLLECTION_NAME, get_model
from ingest.loader import CONFIG_PATH as CORPUS_PATH

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "retrieval.yaml"
DEFAULT_TOP_N = 6


@dataclass(frozen=True)
class Hit:
    chunk_id: str
    text: str
    score: float
    url: str
    heading: str
    scheme: str
    fetched_at: str
    category: str = ""
    plan: str = ""
    content_type: str = ""


def load_config(path: Path = CONFIG_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _boundary(term: str) -> str:
    return rf"\b{re.escape(term)}\b"


def detect_filter(question: str, config: dict) -> tuple[set[str] | None, str]:
    """Return (approved doc ids to filter on, reason for empty result)."""
    lowered = question.lower()

    for term in config.get("out_of_scope_terms", []):
        if re.search(_boundary(term), lowered):
            return None, "out_of_scope"

    matched = {
        doc_id
        for doc_id, aliases in (config.get("aliases") or {}).items()
        if any(re.search(_boundary(alias), lowered) for alias in aliases)
    }
    return (matched or None), ""


def _corpus_schemes() -> dict[str, str]:
    entries = yaml.safe_load(CORPUS_PATH.read_text(encoding="utf-8"))["corpus"]
    return {entry["id"]: entry["scheme"] for entry in entries}


def get_collection() -> Any:
    import chromadb

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    return client.get_collection(COLLECTION_NAME)


def _to_hit(metadata: dict, document: str, distance: float) -> Hit:
    return Hit(
        chunk_id=str(metadata.get("chunk_id") or ""),
        text=document,
        score=round(1.0 - float(distance), 4),
        url=str(metadata.get("url") or ""),
        heading=str(metadata.get("heading") or ""),
        scheme=str(metadata.get("scheme") or ""),
        fetched_at=str(metadata.get("fetched_at") or ""),
        category=str(metadata.get("category") or ""),
        plan=str(metadata.get("plan") or ""),
        content_type=str(metadata.get("content_type") or ""),
    )


def post_filter(
    hits: list[Hit],
    *,
    floor: float = 0.25,
    max_per_heading: int = 2,
) -> list[Hit]:
    """Drop weak hits and cap repeated headings *within one scheme*."""
    counts: Counter[tuple[str, str]] = Counter()
    kept: list[Hit] = []
    for hit in hits:
        if hit.score < floor or not hit.text or not hit.url:
            continue
        key = (hit.scheme, hit.heading)
        if counts[key] >= max_per_heading:
            continue
        counts[key] += 1
        kept.append(hit)
    return kept


def retrieve_with_reason(
    question: str,
    *,
    top_n: int = DEFAULT_TOP_N,
    config: dict | None = None,
    collection: Any = None,
) -> tuple[list[Hit], str]:
    """Retrieve chunks plus an empty-result reason ('' when successful)."""
    config = config if config is not None else load_config()
    settings = config.get("retrieval") or {}

    approved_ids, reason = detect_filter(question, config)
    if approved_ids is None and reason:
        return [], reason

    try:
        store = collection if collection is not None else get_collection()
    except Exception:
        return [], "index_missing"

    where = None
    if approved_ids:
        entries = yaml.safe_load(CORPUS_PATH.read_text(encoding="utf-8"))["corpus"]
        schemes = [
            scheme
            for doc_id, scheme in _corpus_schemes().items()
            if doc_id in approved_ids
        ]
        shared_schemes = {
            entry["scheme"]
            for entry in entries
            if entry.get("category") in {"AMC", "Reference"}
        }
        schemes = list(dict.fromkeys([*schemes, *shared_schemes]))
        if schemes:
            where = {"scheme": {"$in": schemes}}

    query_vector = get_model().encode(
        [question],
        normalize_embeddings=True,
        convert_to_numpy=True,
    )[0]

    results = store.query(
        query_embeddings=[query_vector.tolist()],
        n_results=int(settings.get("top_k", 12)),
        where=where,
        include=["metadatas", "documents", "distances"],
    )

    hits = [
        _to_hit(metadata, document, distance)
        for metadata, document, distance in zip(
            results["metadatas"][0],
            results["documents"][0],
            results["distances"][0],
            strict=True,
        )
    ]
    hits = post_filter(
        hits,
        floor=float(settings.get("score_floor", 0.25)),
        max_per_heading=int(settings.get("max_per_heading", 2)),
    )
    hits.sort(key=lambda hit: hit.score, reverse=True)
    hits = hits[:top_n]

    if not hits:
        return [], "no_relevant_context"
    return hits, ""


def retrieve(question: str, *, top_n: int = DEFAULT_TOP_N) -> list[Hit]:
    hits, _ = retrieve_with_reason(question, top_n=top_n)
    return hits


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 4 - retrieve chunks for a question")
    parser.add_argument("question", help="question to retrieve context for")
    parser.add_argument("--top-n", type=int, default=DEFAULT_TOP_N, help="final hit count")
    args = parser.parse_args(argv)

    hits, reason = retrieve_with_reason(args.question, top_n=args.top_n)
    if not hits:
        print(f"no chunks retrieved ({reason})")
        return 0

    for rank, hit in enumerate(hits, 1):
        preview = " ".join(hit.text.split())[:110]
        print(f"{rank}. {hit.score:.3f}  {hit.scheme} > {hit.heading}")
        print(f"    {hit.url}")
        print(f"    {preview}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
