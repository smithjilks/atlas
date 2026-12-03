from datetime import UTC, datetime
from uuid import uuid4

from atlas_ingest.chunking import Block
from atlas_ingest.embeddings import SparseVector
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.index_versions import FixedTargets, IndexTarget
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.parsing import ParsedDocument
from tests.test_chunking import Words


class FakeEmbedder:
    dimension = 2

    def __init__(self) -> None:
        self.texts: list[str] = []

    def embed_documents(self, texts):
        self.texts.extend(texts)
        return [[float(len(t)), 1.0] for t in texts]

    def embed_query(self, text):
        return [1.0, 0.0]


class FakeSparse:
    def encode_documents(self, texts):
        return [SparseVector([len(t)], [1.0]) for t in texts]

    def encode_query(self, text):
        return SparseVector([0], [1.0])


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def replace(self, *args) -> None:
        self.calls.append(args)


def single(index, embedder) -> FixedTargets:
    return FixedTargets(IndexTarget(index, embedder))


def event() -> DocumentUploaded:
    return DocumentUploaded(
        version=1,
        documentId=uuid4(),
        tenantId=uuid4(),
        filename="handbook.pdf",
        contentType="application/pdf",
        sizeBytes=10,
        contentHash="a" * 64,
        storageKey="k",
        uploadedAt=datetime.now(UTC),
    )


def test_chunks_embed_with_heading_paths_then_store_sections_and_points() -> None:
    embedder, sections, index = FakeEmbedder(), Recorder(), Recorder()
    indexing = DocumentIndexing(Words(), FakeSparse(), sections, single(index, embedder))
    parsed = ParsedDocument(
        1,
        40,
        b"{}",
        (
            Block("heading", "Leave"),
            Block("text", "Everyone gets 25 days.", 1),
            Block("heading", "Hours"),
            Block("text", "Core hours are 10 to 4.", 1),
        ),
    )
    uploaded = event()

    count = indexing.index(uploaded, parsed)

    assert count == 2
    assert embedder.texts == ["Leave\n\nEveryone gets 25 days.", "Hours\n\nCore hours are 10 to 4."]
    ((document, stored_sections),) = sections.calls
    assert (document.tenant_id, document.document_id) == (uploaded.tenant_id, uploaded.document_id)
    assert [s.heading_path for s in stored_sections] == [("Leave",), ("Hours",)]
    ((_, chunks, vectors, parents),) = index.calls
    assert [c.text for c in chunks] == ["Everyone gets 25 days.", "Core hours are 10 to 4."]
    assert [v.sparse.indices for v in vectors] == [[len(t)] for t in embedder.texts]
    assert vectors[0].dense == [float(len(embedder.texts[0])), 1.0]
    assert parents == {0: "Everyone gets 25 days.", 1: "Core hours are 10 to 4."}


def test_only_short_sections_travel_whole_with_their_chunks() -> None:
    index = Recorder()
    indexing = DocumentIndexing(
        Words(), FakeSparse(), Recorder(), single(index, FakeEmbedder()), parent_max_tokens=5
    )
    parsed = ParsedDocument(
        1,
        40,
        b"{}",
        (
            Block("heading", "Short"),
            Block("text", "Four words in here.", 1),
            Block("heading", "Long"),
            Block("text", "This one has rather more than five words in it.", 1),
        ),
    )

    indexing.index(event(), parsed)

    ((_, _, _, parents),) = index.calls
    assert parents == {0: "Four words in here."}


def test_a_document_without_blocks_still_clears_its_older_versions() -> None:
    sections, index = Recorder(), Recorder()

    count = DocumentIndexing(Words(), FakeSparse(), sections, single(index, FakeEmbedder())).index(
        event(), ParsedDocument(1, 0, b"{}")
    )

    assert count == 0
    assert index.calls[0][1] == []
