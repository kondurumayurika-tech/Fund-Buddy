"""RAG ingestion pipeline: Loading -> Chunking -> Embedding -> Indexing.

All four ingestion stages are implemented; retrieval/generation are separate
modules added in later phases. Run `python -m ingest.pipeline --progress` to
see the embedding progress bar.
"""

from __future__ import annotations

import argparse
import logging
import sys

from ingest.chunker import DOCS_PATH, chunk_documents, write_chunks
from ingest.embedder import embed_chunks, index_chunks, save_vectors
from ingest.loader import load_corpus, write_documents

log = logging.getLogger("ingest.pipeline")


def run(*, force: bool = False, progress: bool = False) -> int:
    log.info("stage 1/4  loading corpus")
    documents = load_corpus(force=force)
    write_documents(documents, DOCS_PATH)
    log.info("stage 1/4  done: %d documents", len(documents))

    log.info("stage 2/4  chunking corpus")
    chunks = chunk_documents(documents)
    chunk_path = write_chunks(chunks)
    log.info("stage 2/4  done: %d chunks -> %s", len(chunks), chunk_path)

    log.info("stage 3/4  embedding chunks")
    ids, vectors = embed_chunks(chunks, progress=progress)
    emb_path, ids_path = save_vectors(vectors, ids)
    log.info("stage 3/4  done: %d x %d vectors -> %s", vectors.shape[0], vectors.shape[1], emb_path)

    log.info("stage 4/4  indexing Chroma collection")
    count = index_chunks(chunks, vectors)
    log.info("stage 4/4  done: %d documents in 'mf_faq_chunks'", count)
    log.info("artifacts: %s, %s", chunk_path, ids_path)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the full ingestion pipeline")
    parser.add_argument("--force", action="store_true", help="refetch pages instead of using cache")
    parser.add_argument("--progress", action="store_true", help="show embedding progress bar")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)-7s %(message)s")
    return run(force=args.force, progress=args.progress)


if __name__ == "__main__":
    sys.exit(main())
