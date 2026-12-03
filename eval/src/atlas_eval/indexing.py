"""Indexes the evaluation corpus with the worker's own code (Docling parsing, chunking, the same
embedding model) into a local, file-backed Qdrant, so retrieval is measured exactly as it runs in
production without a Qdrant server.

The index is kept under eval/.cache, named after a hash of the corpus and of the worker's
chunking settings, so it is rebuilt only when either changes.
"""

import datetime as dt
import hashlib
import logging
import shutil
import uuid
from collections.abc import Sequence
from pathlib import Path

from qdrant_client import QdrantClient

from atlas_eval import corpus
from atlas_ingest.chunking import Section
from atlas_ingest.embeddings import (
    DEFAULT_MODEL,
    SPARSE_MODEL,
    Bm25Encoder,
    SentenceTransformerEmbedder,
)
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.index import IndexedDocument, QdrantChunkIndex
from atlas_ingest.index_versions import FixedTargets, IndexTarget
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.parsing import DoclingParser

logger = logging.getLogger(__name__)

TENANT = uuid.UUID("0e7a1000-0000-4000-8000-000000000001")
COLLECTION = "atlas_chunks"
CACHE_DIR = Path(__file__).resolve().parents[2] / ".cache"
_NAMESPACE = uuid.UUID("0e7a1000-0000-4000-8000-0000000000ff")


class _Sections:
    """Sections stay in memory: answering reads chunks from Qdrant, not sections."""

    def replace(self, document: IndexedDocument, sections: Sequence[Section]) -> None:
        pass


# Sections up to this many tokens travel whole with their chunks (the worker's default).
PARENT_MAX_TOKENS = 1000


def corpus_key(
    sources: Sequence[corpus.Source],
    max_tokens: int,
    overlap: float,
    embedding_model: str = DEFAULT_MODEL,
) -> str:
    digest = hashlib.sha256(
        f"{embedding_model}|{SPARSE_MODEL}|{max_tokens}|{overlap}|{PARENT_MAX_TOKENS}".encode()
    )
    for source in sources:
        digest.update(source.filename.encode())
        digest.update(corpus.render(source))
    return digest.hexdigest()[:16]


def build(
    sources: Sequence[corpus.Source] | None = None,
    max_tokens: int = 500,
    overlap: float = 0.15,
    cache_dir: Path = CACHE_DIR,
    embedding_model: str = DEFAULT_MODEL,
) -> QdrantClient:
    """A client for an index of the corpus, built now or reused from the cache. Chunks are
    sized with the default model's tokenizer whatever ``embedding_model`` embeds them, as the
    worker does, so every index holds the same chunks."""
    sources = list(sources if sources is not None else corpus.load())
    path = cache_dir / f"index-{corpus_key(sources, max_tokens, overlap, embedding_model)}"
    done = path / "complete"
    if done.exists():
        logger.info("Reusing the index in %s", path)
        return QdrantClient(path=str(path))
    shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True)
    client = QdrantClient(path=str(path))
    sizing = SentenceTransformerEmbedder()
    embedder = (
        sizing if embedding_model == DEFAULT_MODEL else SentenceTransformerEmbedder(embedding_model)
    )
    chunk_index = QdrantChunkIndex(client, COLLECTION, embedder.dimension)
    chunk_index.ensure_collection()
    indexing = DocumentIndexing(
        sizing.tokenizer(),
        Bm25Encoder(),
        _Sections(),
        FixedTargets(IndexTarget(chunk_index, embedder)),
        max_tokens,
        overlap,
        PARENT_MAX_TOKENS,
    )
    parser = DoclingParser()
    for source in sources:
        data = corpus.render(source)
        parsed = parser.parse(source.filename, data)
        indexing.index(_uploaded(source, data), parsed)
    done.touch()
    logger.info("Indexed %d documents into %s", len(sources), path)
    return client


def document_id(filename: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, filename)


def _uploaded(source: corpus.Source, data: bytes) -> DocumentUploaded:
    return DocumentUploaded.model_validate(
        {
            "version": 1,
            "documentId": document_id(source.filename),
            "tenantId": TENANT,
            "filename": source.filename,
            "contentType": source.content_type,
            "sizeBytes": len(data),
            "contentHash": hashlib.sha256(data).hexdigest(),
            "storageKey": f"eval/{source.filename}",
            "uploadedAt": dt.datetime(2026, 1, 1, tzinfo=dt.UTC),
        }
    )
