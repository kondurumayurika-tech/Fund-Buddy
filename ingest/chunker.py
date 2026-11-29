"""Stage 2 - CHUNKING.

Turn loaded documents into retrieval-sized, self-describing chunks.

Strategy (heading-first, table-preserving):
1. Facts are grouped into one ``Key facts`` chunk per page (never split a
   ``Label: Value`` pair).
2. Each section from the loader is already heading-scoped; split only sections
   that exceed the token budget.
3. Long sections split on line boundaries; a trailing overlap is repeated so
   a sentence crossing the boundary is still retrievable.
4. Every chunk embeds a breadcrumb so it is understandable on its own:
   ``<Scheme> — <Plan> > <Heading> — <body>``.
5. Chunk ids are stable: sha1(url + index + text)[:16].
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
DOCS_PATH = ROOT / "artifacts" / "processed" / "documents.jsonl"
CHUNKS_PATH = ROOT / "artifacts" / "processed" / "chunks.jsonl"

DEFAULT_TARGET_TOKENS = 500
DEFAULT_OVERLAP_TOKENS = 80
SMALL_UNIT_TOKENS = 120
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
EMBEDDING_VERSION = "1"


@dataclass
class Chunk:
    chunk_id: str
    url: str
    page_title: str
    scheme: str
    plan: str | None
    category: str
    heading: str
    content_type: str
    body: str
    text: str
    token_count: int
    source_index: int
    fetched_at: str
    embedding_model: str = EMBEDDING_MODEL
    embedding_version: str = EMBEDDING_VERSION
    metadata: dict[str, Any] = field(default_factory=dict)


def approx_tokens(text: str) -> int:
    """Cheap, deterministic token estimate (~4 chars/token) - no tokenizer dep."""
    return max(1, (len(text) + 3) // 4)


def _as_dict(document: Any) -> dict:
    if hasattr(document, "__dataclass_fields__"):
        return asdict(document)
    return dict(document)


def _tail_lines(lines: list[str], overlap_tokens: int) -> list[str]:
    kept: list[str] = []
    total = 0
    for line in reversed(lines):
        kept.insert(0, line)
        total += approx_tokens(line)
        if total >= overlap_tokens:
            break
    return kept


def _split_long_line(line: str, target: int, overlap: int) -> list[str]:
    """Last-resort word-level split for a single over-budget line."""
    words = line.split()
    size = max(1, target * 4 // 5)
    step = max(1, size - min(overlap, size // 2))
    if len(words) <= size:
        return [line]
    return [" ".join(words[start : start + size]) for start in range(0, len(words), step)]


def _split_section(body: str, target: int, overlap: int) -> list[str]:
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if not lines:
        return []

    pieces: list[str] = []
    buffer: list[str] = []

    for line in lines:
        if approx_tokens(line) > target:
            if buffer:
                pieces.append("\n".join(buffer))
                buffer = []
            pieces.extend(_split_long_line(line, target, overlap))
            continue

        candidate = "\n".join([*buffer, line])
        if buffer and approx_tokens(candidate) > target:
            pieces.append("\n".join(buffer))
            buffer = _tail_lines(buffer, overlap) + [line]
        else:
            buffer.append(line)

    if buffer:
        pieces.append("\n".join(buffer))
    return pieces


def _merge_small(units: list[tuple[str, str, str]], target: int) -> list[tuple[str, str, str]]:
    """Fold very short sibling blocks into the previous block of the same kind."""
    merged: list[tuple[str, str, str]] = []
    for heading, body, kind in units:
        if (
            merged
            and merged[-1][2] == kind
            and approx_tokens(body) < SMALL_UNIT_TOKENS
            and approx_tokens(merged[-1][1]) + approx_tokens(body) <= target
        ):
            previous = merged[-1]
            merged[-1] = (previous[0], previous[1] + "\n" + body, kind)
        else:
            merged.append((heading, body, kind))
    return merged


def _breadcrumb(scheme: str, plan: str | None, heading: str) -> str:
    prefix = f"{scheme} — {plan}" if plan else scheme
    return f"{prefix} > {heading} — "


def chunk_documents(
    documents: list[Any],
    *,
    target_tokens: int = DEFAULT_TARGET_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    chunks: list[Chunk] = []

    for document in documents:
        data = _as_dict(document)
        url = data["url"]
        scheme = data["scheme"]
        plan = data.get("plan")
        units: list[tuple[str, str, str]] = []
        fact_lines: list[str] = []

        for section in data.get("sections", []):
            heading = section.get("heading") or "Overview"
            body = (section.get("text") or "").strip()
            kind = section.get("kind") or "text"
            if not body:
                continue

            if kind == "fact":
                fact_lines.append(body)
                continue

            if fact_lines:
                units.append(("Key facts", "\n".join(fact_lines), "fact"))
                fact_lines = []

            for piece in _split_section(body, target_tokens, overlap_tokens):
                units.append((heading, piece, kind))

        if fact_lines:
            units.append(("Key facts", "\n".join(fact_lines), "fact"))

        units = _merge_small(units, target_tokens)

        for index, (heading, body, kind) in enumerate(units):
            text = _breadcrumb(scheme, plan, heading) + body
            chunk_id = hashlib.sha1(f"{url}|{index}|{text}".encode()).hexdigest()[:16]
            metadata = {
                "chunk_id": chunk_id,
                "url": url,
                "page_title": data.get("page_title", ""),
                "scheme": scheme,
                "plan": plan,
                "category": data.get("category", ""),
                "heading": heading,
                "content_type": kind,
                "fetched_at": data.get("fetched_at", ""),
                "embedding_model": EMBEDDING_MODEL,
                "embedding_version": EMBEDDING_VERSION,
            }
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    url=url,
                    page_title=data.get("page_title", ""),
                    scheme=scheme,
                    plan=plan,
                    category=data.get("category", ""),
                    heading=heading,
                    content_type=kind,
                    body=body,
                    text=text,
                    token_count=approx_tokens(text),
                    source_index=index,
                    fetched_at=data.get("fetched_at", ""),
                    metadata=metadata,
                )
            )

    return chunks


def write_chunks(chunks: list[Chunk], out_path: Path = CHUNKS_PATH) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(asdict(chunk), ensure_ascii=False) + "\n")
    return out_path


def load_documents(path: Path = DOCS_PATH) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} not found - run `python -m ingest.pipeline` first")
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def print_stats(chunks: list[Chunk]) -> None:
    sizes = [chunk.token_count for chunk in chunks]
    by_page = Counter(chunk.scheme for chunk in chunks)
    by_type = Counter(chunk.content_type for chunk in chunks)

    print()
    print(f"{'chunks':<10} {len(chunks)}")
    print(
        f"{'tokens':<10} min={min(sizes)} median={int(statistics.median(sizes))} "
        f"max={max(sizes)} total={sum(sizes)}"
    )
    print()
    print("per page:")
    for scheme, count in by_page.items():
        print(f"  {scheme:<28} {count:>4}")
    print()
    print("per type:")
    for kind, count in by_type.most_common():
        print(f"  {kind:<28} {count:>4}")
    print()
    print("first three chunks:")
    for chunk in chunks[:3]:
        preview = re.sub(r"\s+", " ", chunk.body)[:90]
        print(f"  {chunk.chunk_id}  [{chunk.token_count:>3} tok] {preview}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2 - chunk the loaded corpus")
    parser.add_argument("--stats", action="store_true", help="print size and count statistics")
    parser.add_argument("--out", type=Path, default=CHUNKS_PATH, help="output JSONL path")
    parser.add_argument(
        "--target",
        type=int,
        default=DEFAULT_TARGET_TOKENS,
        help="target tokens per chunk",
    )
    parser.add_argument(
        "--overlap",
        type=int,
        default=DEFAULT_OVERLAP_TOKENS,
        help="overlap tokens between split sections",
    )
    args = parser.parse_args(argv)

    documents = load_documents()
    chunks = chunk_documents(
        documents,
        target_tokens=args.target,
        overlap_tokens=args.overlap,
    )
    path = write_chunks(chunks, args.out)
    print(f"{len(chunks)} chunks -> {path}")
    if args.stats:
        print_stats(chunks)
    return 0


if __name__ == "__main__":
    sys.exit(main())
