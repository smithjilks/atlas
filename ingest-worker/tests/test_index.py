"""The chunk index against a real Qdrant."""

import uuid
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient, models

from atlas_ingest.chunking import Chunk
from atlas_ingest.embeddings import SparseVector
from atlas_ingest.index import (
    EVERYONE,
    ChunkVectors,
    IndexedDocument,
    OutdatedCollectionError,
    QdrantChunkIndex,
    section_id,
)

DIMENSION = 4


@pytest.fixture
def index(qdrant_url: str) -> QdrantChunkIndex:
    index = QdrantChunkIndex(QdrantClient(url=qdrant_url), f"test_{uuid.uuid4().hex}", DIMENSION)
    index.ensure_collection()
    return index


def vectors(*dense: list[float]) -> list[ChunkVectors]:
    return [
        ChunkVectors(list(map(float, d)), SparseVector([i], [1.0])) for i, d in enumerate(dense)
    ]


def chunks(*texts: str) -> list[Chunk]:
    return [Chunk(i, 0, "text", t, ("Policy",), (1,), 3) for i, t in enumerate(texts)]


def document(tenant=None, content_hash="a" * 64, groups=(EVERYONE,)) -> IndexedDocument:
    return IndexedDocument(tenant or uuid4(), uuid4(), content_hash, "policy.pdf", groups)


def test_search_only_returns_the_tenants_own_chunks(index: QdrantChunkIndex) -> None:
    mine, theirs = document(), document()
    # The other tenant's chunk is the closer match; the filter must still leave it out.
    index.replace(mine, chunks("ours"), vectors([1.0, 0.2, 0, 0]))
    index.replace(theirs, chunks("theirs"), vectors([1.0, 0, 0, 0]))

    hits = index.search(mine.tenant_id, [1.0, 0, 0, 0], limit=10)

    assert [h.text for h in hits] == ["ours"]
    assert hits[0].document_id == mine.document_id
    assert hits[0].section_id == section_id(mine.document_id, mine.content_hash, 0)
    assert index.search(uuid4(), [1.0, 0, 0, 0]) == []


def test_results_are_ordered_by_similarity(index: QdrantChunkIndex) -> None:
    doc = document()
    index.replace(
        doc, chunks("far", "near", "middle"), vectors([0, 1, 0, 0], [1, 0, 0, 0], [0.7, 0.7, 0, 0])
    )

    hits = index.search(doc.tenant_id, [1, 0, 0, 0], limit=2)

    assert [h.text for h in hits] == ["near", "middle"]
    assert hits[0].score > hits[1].score
    assert (hits[0].heading_path, hits[0].pages, hits[0].filename) == (
        ("Policy",),
        (1,),
        "policy.pdf",
    )


def test_reindexing_a_version_overwrites_and_a_new_version_replaces(
    index: QdrantChunkIndex,
) -> None:
    doc = document()
    index.replace(doc, chunks("one", "two"), vectors([1, 0, 0, 0], [0, 1, 0, 0]))
    index.replace(doc, chunks("one", "two"), vectors([1, 0, 0, 0], [0, 1, 0, 0]))
    assert index.count(doc.tenant_id) == 2

    new_version = IndexedDocument(doc.tenant_id, doc.document_id, "b" * 64, doc.filename)
    index.replace(new_version, chunks("three"), vectors([0, 0, 1, 0]))

    assert index.count(doc.tenant_id) == 1
    assert [h.text for h in index.search(doc.tenant_id, [0, 0, 1, 0])] == ["three"]


def test_search_respects_groups(index: QdrantChunkIndex) -> None:
    tenant = uuid4()
    index.replace(document(tenant), chunks("shared"), vectors([1, 0, 0, 0]))
    index.replace(
        document(tenant, groups=("partners",)), chunks("partners only"), vectors([1, 0, 0, 0])
    )

    everyone = index.search(tenant, [1, 0, 0, 0], limit=10)
    partners = index.search(tenant, [1, 0, 0, 0], limit=10, groups=(EVERYONE, "partners"))

    assert [h.text for h in everyone] == ["shared"]
    assert sorted(h.text for h in partners) == ["partners only", "shared"]


def test_a_document_with_no_chunks_clears_older_versions(index: QdrantChunkIndex) -> None:
    doc = document()
    index.replace(doc, chunks("old"), vectors([1, 0, 0, 0]))

    index.replace(IndexedDocument(doc.tenant_id, doc.document_id, "c" * 64, "x"), [], [])

    assert index.count(doc.tenant_id) == 0


def test_creating_the_collection_twice_is_harmless(index: QdrantChunkIndex) -> None:
    index.ensure_collection()


def test_rejects_mismatched_vectors(index: QdrantChunkIndex) -> None:
    with pytest.raises(ValueError, match="one vector per chunk"):
        index.replace(document(), chunks("a", "b"), vectors([1, 0, 0, 0]))


def test_a_collection_without_sparse_vectors_is_refused(qdrant_url: str) -> None:
    client = QdrantClient(url=qdrant_url)
    name = f"test_{uuid.uuid4().hex}"
    client.create_collection(
        name, vectors_config=models.VectorParams(size=DIMENSION, distance=models.Distance.COSINE)
    )
    with pytest.raises(OutdatedCollectionError, match="before hybrid search"):
        QdrantChunkIndex(client, name, DIMENSION).ensure_collection()


def test_chunks_of_short_sections_carry_the_section(index: QdrantChunkIndex) -> None:
    doc = document()
    two = [
        Chunk(0, 0, "text", "first half", ("Policy",), (1,), 2),
        Chunk(1, 0, "text", "second half", ("Policy",), (1,), 2),
        Chunk(2, 1, "text", "a long section's chunk", ("Other",), (2,), 4),
    ]
    index.replace(doc, two, vectors([1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]), {0: "whole"})

    points, _ = index._client.scroll(index._collection, with_payload=True, limit=10)
    by_text = {p.payload["text"]: p.payload for p in points}
    assert by_text["first half"]["section_text"] == "whole"
    assert by_text["second half"]["section_text"] == "whole"
    assert "section_text" not in by_text["a long section's chunk"]
