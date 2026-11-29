"""Phase 3 tests - metadata integrity plus opt-in model/vector-store checks.

The slow integration test only runs with ``RUN_MODEL_TESTS=1`` because it
downloads the embedding model the first time.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from ingest.embedder import ROOT, chroma_metadata, chunk_ids, load_chunks

CHUNKS = ROOT / "artifacts" / "processed" / "chunks.jsonl"


def sample_chunks() -> list[dict]:
    if not CHUNKS.exists():
        pytest.skip("run `python -m ingest.pipeline` first")
    return load_chunks()[:8]


def test_chunk_ids_match_source() -> None:
    chunks = sample_chunks()
    assert chunk_ids(chunks) == [chunk["chunk_id"] for chunk in chunks]
    assert all(len(chunk_id) == 16 for chunk_id in chunk_ids(chunks))


def test_chroma_metadata_has_no_none_values() -> None:
    for chunk in sample_chunks():
        metadata = chroma_metadata(chunk)
        assert all(isinstance(value, str) for value in metadata.values())
        assert metadata["url"].startswith("https://groww.in/")
        assert metadata["plan"] in ("Direct Growth", "")


def test_chroma_metadata_handles_missing_plan() -> None:
    metadata = chroma_metadata({"plan": None, "url": "x"})
    assert metadata["plan"] == ""


def test_saved_artifacts_match_all_chunks() -> None:
    chunks = load_chunks()
    saved = ROOT / "artifacts" / "processed" / "chunk_ids.json"
    if not saved.exists():
        pytest.skip("run `python -m ingest.embedder` first")
    assert json.loads(saved.read_text(encoding="utf-8")) == chunk_ids(chunks)


@pytest.mark.skipif(
    os.getenv("RUN_MODEL_TESTS") != "1",
    reason="set RUN_MODEL_TESTS=1 to download the model and test Chroma",
)
def test_embedding_and_index_round_trip(tmp_path: Path) -> None:
    import numpy as np

    from ingest.embedder import embed_chunks, index_chunks, save_vectors

    chunks = [chunk for chunk in load_chunks() if chunk["content_type"] == "fact"]
    ids, vectors = embed_chunks(chunks)
    assert vectors.shape == (len(chunks), 384)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3)

    # Use a throwaway index and file paths so the real artifacts stay intact.
    count = index_chunks(chunks, vectors, chroma_dir=tmp_path / "chroma", collection_name="test")
    assert count == len(chunks)
    assert len(set(ids)) == len(chunks)

    emb_path, ids_path = save_vectors(
        vectors,
        ids,
        emb_path=tmp_path / "v.npy",
        ids_path=tmp_path / "i.json",
    )
    assert emb_path.exists()
    assert json.loads(ids_path.read_text(encoding="utf-8")) == ids
