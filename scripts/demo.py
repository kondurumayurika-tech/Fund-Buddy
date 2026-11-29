"""Phase 9 - show every stage with the real artifacts.

Run: `python -m scripts.demo` or `python scripts/demo.py`.
Without a Groq key the answer stage uses the deterministic fake generator from
the eval harness and says so explicitly.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from eval.run_eval import ContextQuoteClient  # noqa: E402
from generation.answerer import GroqClient, answer  # noqa: E402
from retrieval.retriever import retrieve_with_reason  # noqa: E402

PROCESSED = ROOT / "artifacts" / "processed"
DEFAULT_QUESTION = "What is the expense ratio of HDFC Large Cap Fund?"


def _jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Demo all RAG stages")
    parser.add_argument("--question", default=DEFAULT_QUESTION)
    args = parser.parse_args(argv)

    print("=" * 72)
    print("STAGE 1 — LOADING")
    documents = _jsonl(PROCESSED / "documents.jsonl")
    print(f"  documents: {len(documents)}")
    for document in documents:
        facts = document.get("facts") or {}
        preview = facts.get("expense_ratio") or facts.get("category") or "AMC overview"
        print(f"  {document['scheme']:<28} {preview}")

    print("\nSTAGE 2 — CHUNKING")
    chunks = _jsonl(PROCESSED / "chunks.jsonl")
    print(f"  chunks:    {len(chunks)}")
    print(f"  example:   {chunks[0]['text'][:110]}")

    print("\nSTAGE 3 — EMBEDDING")
    try:
        import numpy as np

        vectors = np.load(PROCESSED / "embeddings.npy")
        print(f"  vectors:   {vectors.shape[0]} x {vectors.shape[1]}")
        print("  store:     artifacts/chroma (mf_faq_chunks, cosine)")
    except (ImportError, OSError) as error:
        print(f"  unavailable: {error}")

    print("\nSTAGE 4 — RETRIEVAL")
    print(f"  question:  {args.question}")
    hits, reason = retrieve_with_reason(args.question)
    if not hits:
        print(f"  no hits ({reason})")
        return 0
    for rank, hit in enumerate(hits[:3], 1):
        print(f"  {rank}. {hit.score:.3f}  {hit.scheme} > {hit.heading}")

    print("\nSTAGE 5 — ANSWER")
    if os.getenv("GROQ_API_KEY"):
        client = GroqClient()
        mode = "live Groq"
    else:
        client = ContextQuoteClient()
        mode = "fake generator (set GROQ_API_KEY for live answers)"
    result = answer(args.question, client=client)
    print(f"  mode:      {mode}")
    print(f"  answer:    {result.text}")
    print(f"  source:    {result.citation_url}")
    print(f"  {result.last_updated}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
