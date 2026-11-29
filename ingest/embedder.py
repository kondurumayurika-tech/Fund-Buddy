"""Stage 3 - EMBEDDING + indexing into ChromaDB.

Embeds the breadcrumb-augmented chunk text with ``all-MiniLM-L6-v2`` (384-d,
L2-normalized), upserts into a persistent Chroma collection, and saves a
plain ``.npy`` copy for offline inspection.

Heavy imports are lazy so Stage 1/2 tooling works without the ML dependencies.
Install them with: ``pip install -r requirements-ml.txt``
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = ROOT / "artifacts" / "processed" / "chunks.jsonl"
EMBEDDINGS_PATH = ROOT / "artifacts" / "processed" / "embeddings.npy"
IDS_PATH = ROOT / "artifacts" / "processed" / "chunk_ids.json"
CHROMA_DIR = ROOT / "artifacts" / "chroma"

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "mf_faq_chunks")
DEFAULT_BATCH_SIZE = 32

_model: Any = None


def get_model() -> Any:
    """Load the embedding model once per process."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model


def _as_dict(chunk: Any) -> dict:
    if hasattr(chunk, "__dataclass_fields__"):
        from dataclasses import asdict

        return asdict(chunk)
    return dict(chunk)


def chunk_ids(chunks: list[Any]) -> list[str]:
    return [_as_dict(chunk)["chunk_id"] for chunk in chunks]


def chroma_metadata(chunk: Any) -> dict[str, str]:
    """Chroma metadata must be scalar; ``None`` is not allowed."""
    data = _as_dict(chunk)
    source = data.get("metadata") or data
    keys = (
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
    )
    return {key: str(source.get(key) or "") for key in keys}


def embed_chunks(
    chunks: list[Any],
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    progress: bool = False,
) -> tuple[list[str], Any]:
    """Return (ids, normalized vectors) for the chunk text."""
    import numpy as np  # noqa: F401 - validated here, used by callers

    model = get_model()
    texts = [_as_dict(chunk)["text"] for chunk in chunks]
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=progress,
    )
    return chunk_ids(chunks), vectors


def index_chunks(
    chunks: list[Any],
    vectors: Any,
    *,
    chroma_dir: Path = CHROMA_DIR,
    collection_name: str = COLLECTION_NAME,
) -> int:
    """Rebuild the collection from scratch so reruns stay idempotent."""
    import chromadb

    client = chromadb.PersistentClient(path=str(chroma_dir))
    try:
        client.delete_collection(collection_name)
    except Exception:  # collection did not exist yet
        pass

    collection = client.create_collection(
        collection_name,
        metadata={"hnsw:space": "cosine"},
    )

    ids = chunk_ids(chunks)
    documents = [_as_dict(chunk)["text"] for chunk in chunks]
    metadatas = [chroma_metadata(chunk) for chunk in chunks]

    for start in range(0, len(ids), 64):
        collection.add(
            ids=ids[start : start + 64],
            embeddings=vectors[start : start + 64].tolist(),
            documents=documents[start : start + 64],
            metadatas=metadatas[start : start + 64],
        )
    return collection.count()


def save_vectors(
    vectors: Any,
    ids: list[str],
    *,
    emb_path: Path = EMBEDDINGS_PATH,
    ids_path: Path = IDS_PATH,
) -> tuple[Path, Path]:
    import numpy as np

    emb_path.parent.mkdir(parents=True, exist_ok=True)
    np.save(emb_path, vectors)
    ids_path.parent.mkdir(parents=True, exist_ok=True)
    ids_path.write_text(json.dumps(ids), encoding="utf-8")
    return emb_path, ids_path


def sanity_check(question: str, chunks: list[Any], vectors: Any, top: int = 3) -> None:
    """Print the closest chunks to a question using raw cosine similarity."""
    import numpy as np

    query = get_model().encode(
        [question], normalize_embeddings=True, convert_to_numpy=True
    )[0]
    scores = vectors @ query
    for position in np.argsort(-scores)[:top]:
        data = _as_dict(chunks[position])
        print(
            f"  {float(scores[position]):.3f}  {data['scheme']} > {data['heading']} "
            f"— {data['body'][:70].replace(chr(10), ' ')}"
        )


def load_chunks(path: Path = CHUNKS_PATH) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} not found - run `python -m ingest.pipeline` first")
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 3 - embed and index chunks")
    parser.add_argument("--progress", action="store_true", help="show embedding progress bar")
    parser.add_argument(
        "--query",
        default="expense ratio of flexi cap",
        help="sanity query to print nearest chunks",
    )
    args = parser.parse_args(argv)

    chunks = load_chunks()
    ids, vectors = embed_chunks(chunks, progress=args.progress)
    count = index_chunks(chunks, vectors)
    emb_path, ids_path = save_vectors(vectors, ids)

    print(f"model:      {EMBEDDING_MODEL}")
    print(f"vectors:    {vectors.shape[0]} x {vectors.shape[1]}")
    print(f"chroma:     {count} documents in '{COLLECTION_NAME}' at {CHROMA_DIR}")
    print(f"saved:      {emb_path.name}, {ids_path.name}")
    print(f"\nsanity query: {args.query!r}")
    sanity_check(args.query, chunks, vectors)
    return 0


if __name__ == "__main__":
    sys.exit(main())
