"""Blue-green index versions against a real Qdrant: building a version with another model,
switching searches to it, and rolling back."""

import json
import uuid
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient, models

from atlas_ingest.chunking import Block, Chunk
from atlas_ingest.embeddings import SparseVector
from atlas_ingest.index import DENSE, SPARSE, ChunkVectors, IndexedDocument, QdrantChunkIndex
from atlas_ingest.index_versions import (
    AliasTargets,
    EmbedderCache,
    IndexVersionError,
    IndexVersions,
)
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.parsing import ParsedDocument
from atlas_ingest.reindex import Reindex, ReindexError, check_model_card, main, status
from tests.test_chunking import Words
from tests.test_indexing import FakeSparse, Recorder, event


class ModelEmbedder:
    """Model "a" embeds every text as [1, 0], model "b" as [0, 1], so each point shows which
    model made it."""

    dimension = 2

    def __init__(self, model: str) -> None:
        self.vector = [1.0, 0.0] if model == "a" else [0.0, 1.0]

    def embed_documents(self, texts):
        return [list(self.vector) for _ in texts]

    def embed_query(self, text):
        return list(self.vector)


@pytest.fixture
def client(qdrant_url: str) -> QdrantClient:
    return QdrantClient(url=qdrant_url)


@pytest.fixture
def versions(client: QdrantClient) -> IndexVersions:
    return IndexVersions(client, f"chunks_{uuid.uuid4().hex[:8]}", "a")


@pytest.fixture
def embedders() -> EmbedderCache:
    return EmbedderCache(ModelEmbedder)


def indexing(client, versions, embedders) -> DocumentIndexing:
    return DocumentIndexing(
        Words(), FakeSparse(), Recorder(), AliasTargets(client, versions, embedders)
    )


def parsed(*texts: str) -> ParsedDocument:
    blocks = [Block("heading", "Leave")] + [Block("text", t, 1) for t in texts]
    return ParsedDocument(1, 10, b"{}", tuple(blocks))


def dense_vectors(client: QdrantClient, collection: str) -> list[list[float]]:
    points, _ = client.scroll(collection, limit=100, with_vectors=[DENSE])
    return [[round(x, 3) for x in p.vector[DENSE]] for p in points]


def test_the_first_version_is_created_once_and_records_its_model(client, versions):
    first = versions.bootstrap(2)
    assert first.collection == f"{versions.alias}_v1"
    assert versions.bootstrap(2) == first
    assert versions.live() == first
    assert versions.version(first.collection).embedding_model == "a"
    assert client.collection_exists(versions.alias)


def test_a_collection_from_before_versions_moves_into_the_first_version(client, versions):
    legacy = QdrantChunkIndex(client, versions.alias, 2)
    legacy.ensure_collection()
    document = IndexedDocument(uuid4(), uuid4(), "h", "leave.pdf")

    chunk = Chunk(0, 0, "text", "25 days", ("Leave",), (1,), 2)
    legacy.replace(document, [chunk], [ChunkVectors([1.0, 0.0], SparseVector([1], [1.0]))])

    first = versions.bootstrap(2)

    assert client.count(first.collection, exact=True).count == 1
    assert versions.live() == first
    assert client.count(versions.alias, exact=True).count == 1


def test_uploads_during_a_reindex_reach_both_versions_each_with_its_own_model(
    client, versions, embedders
):
    live = versions.bootstrap(2)
    following = versions.start("b", 2)

    indexing(client, versions, embedders).index(event(), parsed("Everyone gets 25 days."))

    assert dense_vectors(client, live.collection) == [[1.0, 0.0]]
    assert dense_vectors(client, following.collection) == [[0.0, 1.0]]


def test_build_reembeds_every_live_chunk_and_keeps_payload_and_bm25(client, versions, embedders):
    live = versions.bootstrap(2)
    index = indexing(client, versions, embedders)
    for text in ("Everyone gets 25 days.", "Core hours are 10 to 4."):
        index.index(event(), parsed(text))

    size = Reindex(client, versions, embedders).build("b")

    following = versions.next()
    assert size == 2
    assert following.embedding_model == "b"
    assert dense_vectors(client, following.collection) == [[0.0, 1.0], [0.0, 1.0]]
    old, _ = client.scroll(live.collection, limit=10, with_payload=True, with_vectors=[SPARSE])
    new, _ = client.scroll(following.collection, limit=10, with_payload=True, with_vectors=[SPARSE])
    assert {str(p.id): (p.payload, p.vector[SPARSE]) for p in old} == {
        str(p.id): (p.payload, p.vector[SPARSE]) for p in new
    }


def test_build_catches_up_with_documents_changed_while_it_ran(client, versions, embedders):
    live = versions.bootstrap(2)
    index = indexing(client, versions, embedders)
    uploaded = event()
    index.index(uploaded, parsed("Everyone gets 25 days."))
    following = versions.start("b", 2)
    # A chunk the live version no longer has (its document was replaced before the next version
    # existed to hear about it), and one the next version missed.
    stale = models.PointStruct(
        id=str(uuid4()),
        vector={DENSE: [0.0, 1.0], SPARSE: models.SparseVector(indices=[1], values=[1.0])},
        payload={"text": "old"},
    )
    client.upsert(following.collection, points=[stale], wait=True)

    Reindex(client, versions, embedders).build("b")

    live_ids = {str(p.id) for p in client.scroll(live.collection, limit=10)[0]}
    next_ids = {str(p.id) for p in client.scroll(following.collection, limit=10)[0]}
    assert next_ids == live_ids


def test_promote_switches_searches_and_rollback_switches_back(client, versions, embedders):
    first = versions.bootstrap(2)
    indexing(client, versions, embedders).index(event(), parsed("Everyone gets 25 days."))
    reindex = Reindex(client, versions, embedders)
    reindex.build("b")

    reindex.promote()

    assert versions.live().embedding_model == "b"
    assert versions.previous() == first
    assert versions.next() is None
    assert dense_vectors(client, versions.alias) == [[0.0, 1.0]]

    versions.rollback()
    assert versions.live() == first
    assert dense_vectors(client, versions.alias) == [[1.0, 0.0]]
    # A rollback can be undone the same way.
    versions.rollback()
    assert versions.live().embedding_model == "b"


def test_the_previous_version_stays_current_so_a_rollback_loses_nothing(
    client, versions, embedders
):
    first = versions.bootstrap(2)
    index = indexing(client, versions, embedders)
    index.index(event(), parsed("Everyone gets 25 days."))
    reindex = Reindex(client, versions, embedders)
    reindex.build("b")
    reindex.promote()

    index.index(event(), parsed("Core hours are 10 to 4."))

    assert client.count(first.collection, exact=True).count == 2
    assert dense_vectors(client, first.collection) == [[1.0, 0.0], [1.0, 0.0]]
    versions.rollback()
    assert client.count(versions.alias, exact=True).count == 2

    # Once retired, it is gone and uploads stop going to it.
    second = versions.previous()
    versions.retire()
    assert versions.previous() is None
    assert not client.collection_exists(second.collection)


def test_a_switch_needs_the_right_versions(client, versions, embedders):
    versions.bootstrap(2)
    with pytest.raises(IndexVersionError):
        versions.promote()
    with pytest.raises(IndexVersionError):
        versions.rollback()
    versions.start("b", 2)
    with pytest.raises(IndexVersionError):
        versions.start("b", 2)
    with pytest.raises(ReindexError):
        Reindex(client, versions, embedders).build("c")
    with pytest.raises(IndexVersionError):
        versions.drop(versions.live().collection)


def test_promote_refuses_an_incomplete_version(client, versions, embedders):
    versions.bootstrap(2)
    indexing(client, versions, embedders).index(event(), parsed("Everyone gets 25 days."))
    versions.start("b", 2)
    with pytest.raises(ReindexError):
        Reindex(client, versions, embedders).promote()
    Reindex(client, versions, embedders).promote(force=True)
    assert versions.live().embedding_model == "b"


def test_abandon_and_drop_remove_versions(client, versions):
    first = versions.bootstrap(2)
    following = versions.start("b", 2)
    versions.abandon()
    assert versions.next() is None
    assert not client.collection_exists(following.collection)
    assert versions.collections() == [first.collection]
    # Two switches later the first version is no longer anyone's previous one.
    for model in ("b", "c"):
        versions.start(model, 2)
        versions.promote()
    with pytest.raises(IndexVersionError):
        versions.drop(versions.previous().collection)
    versions.drop(first.collection)
    assert first.collection not in versions.collections()


def test_only_a_model_that_passed_its_evaluation_is_used(tmp_path):
    with pytest.raises(ReindexError, match="no model_card"):
        check_model_card(str(tmp_path))
    (tmp_path / "model_card.json").write_text(json.dumps({"passed": False}))
    with pytest.raises(ReindexError, match="failed"):
        check_model_card(str(tmp_path))
    (tmp_path / "model_card.json").write_text(json.dumps({"passed": True}))
    check_model_card(str(tmp_path))


def test_status_lists_versions_with_their_aliases(client, versions):
    versions.bootstrap(2)
    versions.start("b", 2)
    lines = status(client, versions).splitlines()
    assert lines == [
        f"{versions.alias}_v1  0 chunks  a  [{versions.alias}]",
        f"{versions.alias}_v2  0 chunks  b  [{versions.next_alias}]",
    ]


def test_the_command_refuses_a_model_without_a_card(qdrant_url, versions, tmp_path, capsys):
    from atlas_ingest.config import Settings

    settings = Settings(qdrant_url=qdrant_url, qdrant_collection=versions.alias)
    assert main(["build", "--model", str(tmp_path)], settings) == 1
    assert "model_card.json" in capsys.readouterr().err
