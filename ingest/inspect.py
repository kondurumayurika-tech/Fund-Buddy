"""Inspect the loaded corpus: section outline and keyword search.

Usage:
    python -m ingest.inspect                 # outline of every document
    python -m ingest.inspect "expense ratio" # matching sections
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

DOCS = Path(__file__).resolve().parent.parent / "artifacts" / "processed" / "documents.jsonl"


def load() -> list[dict]:
    if not DOCS.exists():
        raise SystemExit(f"{DOCS} not found - run `python -m ingest.pipeline` first")
    return [
        json.loads(line)
        for line in DOCS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def outline(documents: list[dict]) -> None:
    for doc in documents:
        print(f"\n{doc['id']}  ({len(doc['sections'])} sections, {doc['char_count']} chars)")
        print(f"  {doc['url']}")
        for section in doc["sections"]:
            preview = section["text"].replace("\n", " ")[:70]
            print(f"   [{section['kind']:<5}] {section['heading'][:45]:<45} {preview}")


def search(documents: list[dict], term: str) -> None:
    needle = term.lower()
    hits = 0
    for doc in documents:
        for section in doc["sections"]:
            haystack = f"{section['heading']}\n{section['text']}".lower()
            if needle in haystack:
                hits += 1
                print(f"\n--- {doc['id']} :: {section['heading']} [{section['kind']}]")
                print(section["text"][:600])
    print(f"\n{hits} matching section(s) for {term!r}")


if __name__ == "__main__":
    docs = load()
    if len(sys.argv) > 1:
        search(docs, " ".join(sys.argv[1:]))
    else:
        outline(docs)
