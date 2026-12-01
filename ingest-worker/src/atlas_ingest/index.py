"""The vector index: document chunks in Qdrant, searchable within one tenant."""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID

from qdrant_client import QdrantClient, models

from atlas_ingest.chunking import Chunk

logger = logging.getLogger(__name__)

# Ids derive from these, so re-indexing the same document version overwrites its points.
_NAMESPACE = UUID("6f0f7a52-30a0-4c6b-9d1e-7d1a1f6d6a10")
# Group every member of a tenant belongs to; documents are shared with it until sharing exists.
EVERYONE = "everyone"


def section_id(document_id: UUID, content_hash: str, section_index: int) -> UUID:
    return uuid.uuid5(_NAMESPACE, f"{document_id}:{content_hash}:section:{section_index}")


def chunk_id(document_id: UUID, content_hash: str, chunk_index: int) -> UUID:
    return uuid.uuid5(_NAMESPACE, f"{document_id}:{content_hash}:chunk:{chunk_index}")


@dataclass(frozen=True)
class IndexedDocument:
    """Which document version the chunks belong to, and who may find them."""

    tenant_id: UUID
    document_id: UUID
    content_hash: str
    filename: str
    acl_groups: tuple[str, ...] = (EVERYONE,)


@dataclass(frozen=True)
class Hit:
    score: float
    document_id: UUID
    filename: str
    chunk_index: int
    section_id: UUID
    heading_path: tuple[str, ...]
    pages: tuple[int, ...]
    text: str


class ChunkIndex(Protocol):
    def replace(
        self, document: IndexedDocument, chunks: Sequence[Chunk], vectors: Sequence[list[float]]
    ) -> None: ...


class QdrantChunkIndex:
    """One collection for every tenant, partitioned by a ``tenant_id`` payload index.

    Qdrant's multitenancy flag (``is_tenant``) stores each tenant's points together, and every
    search filters on the tenant inside the vector search (not afterwards), so a tenant's top
    results are never crowded out, or leaked, by another tenant's chunks.
    """

    def __init__(self, client: QdrantClient, collection: str, dimension: int) -> None:
        self._client = client
        self._collection = collection
        self._dimension = dimension

    def ensure_collection(self) -> None:
        if self._client.collection_exists(self._collection):
            return
        self._client.create_collection(
            self._collection,
            vectors_config=models.VectorParams(
                size=self._dimension, distance=models.Distance.COSINE
            ),
        )
        keyword = models.PayloadSchemaType.KEYWORD
        self._client.create_payload_index(
            self._collection,
            "tenant_id",
            models.KeywordIndexParams(type=models.KeywordIndexType.KEYWORD, is_tenant=True),
        )
        for field in ("document_id", "acl_groups"):
            self._client.create_payload_index(self._collection, field, keyword)
        logger.info(
            "Created Qdrant collection %s (%d dimensions)", self._collection, self._dimension
        )

    def replace(
        self, document: IndexedDocument, chunks: Sequence[Chunk], vectors: Sequence[list[float]]
    ) -> None:
        """Writes this version's chunks, then removes any other version's, so the document is
        searchable throughout."""
        if len(chunks) != len(vectors):
            raise ValueError("one vector per chunk")
        points = [
            models.PointStruct(
                id=str(chunk_id(document.document_id, document.content_hash, chunk.index)),
                vector=vector,
                payload=self._payload(document, chunk),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        if points:
            self._client.upsert(self._collection, points=points, wait=True)
        self._client.delete(
            self._collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[_match("document_id", str(document.document_id))],
                    must_not=[_match("content_hash", document.content_hash)],
                )
            ),
            wait=True,
        )

    def search(
        self,
        tenant_id: UUID,
        vector: list[float],
        limit: int = 5,
        groups: Sequence[str] = (EVERYONE,),
    ) -> list[Hit]:
        """The tenant's chunks nearest to ``vector``, among those shared with any of
        ``groups``."""
        result = self._client.query_points(
            self._collection,
            query=vector,
            query_filter=models.Filter(
                must=[
                    _match("tenant_id", str(tenant_id)),
                    models.FieldCondition(
                        key="acl_groups", match=models.MatchAny(any=list(groups))
                    ),
                ]
            ),
            limit=limit,
            with_payload=True,
        )
        return [_hit(point.score, point.payload or {}) for point in result.points]

    def count(self, tenant_id: UUID | None = None) -> int:
        condition = models.Filter(must=[_match("tenant_id", str(tenant_id))]) if tenant_id else None
        return self._client.count(self._collection, count_filter=condition, exact=True).count

    @staticmethod
    def _payload(document: IndexedDocument, chunk: Chunk) -> dict[str, Any]:
        return {
            "tenant_id": str(document.tenant_id),
            "document_id": str(document.document_id),
            "content_hash": document.content_hash,
            "filename": document.filename,
            "acl_groups": list(document.acl_groups),
            "chunk_index": chunk.index,
            "section_id": str(
                section_id(document.document_id, document.content_hash, chunk.section_index)
            ),
            "kind": chunk.kind,
            "heading_path": list(chunk.heading_path),
            "pages": list(chunk.pages),
            "text": chunk.text,
        }


def _match(key: str, value: str) -> models.FieldCondition:
    return models.FieldCondition(key=key, match=models.MatchValue(value=value))


def _hit(score: float, payload: dict[str, Any]) -> Hit:
    return Hit(
        score=score,
        document_id=UUID(payload["document_id"]),
        filename=payload["filename"],
        chunk_index=payload["chunk_index"],
        section_id=UUID(payload["section_id"]),
        heading_path=tuple(payload["heading_path"]),
        pages=tuple(payload["pages"]),
        text=payload["text"],
    )
