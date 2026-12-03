"""Real documents through parsing, chunking, embedding and indexing, then searched per tenant."""

import uuid
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from qdrant_client import QdrantClient

from atlas_ingest.config import Settings
from atlas_ingest.embeddings import Bm25Encoder, SentenceTransformerEmbedder
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.index import QdrantChunkIndex
from atlas_ingest.index_versions import FixedTargets, IndexTarget
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.parsing import DoclingParser
from atlas_ingest.sections import PostgresSectionStore
from tests.documents import docx, pdf
from tests.test_ledger import settings  # noqa: F401  (migrated database fixture)


@pytest.fixture(scope="module")
def embedder() -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder()


@pytest.fixture
def pipeline(qdrant_url: str, settings: Settings, embedder):  # noqa: F811
    index = QdrantChunkIndex(QdrantClient(url=qdrant_url), f"test_{uuid.uuid4().hex}", 384)
    index.ensure_collection()
    sections = PostgresSectionStore(settings.database_conninfo)
    yield (
        DocumentIndexing(
            embedder.tokenizer(),
            Bm25Encoder(),
            sections,
            FixedTargets(IndexTarget(index, embedder)),
        ),
        index,
        sections,
    )
    sections.close()


def upload(tenant, filename: str, data: bytes):
    event = DocumentUploaded(
        version=1,
        documentId=uuid4(),
        tenantId=tenant,
        filename=filename,
        contentType="application/pdf",
        sizeBytes=len(data),
        contentHash=uuid.uuid4().hex * 2,
        storageKey="k",
        uploadedAt=datetime.now(UTC),
    )
    return event, DoclingParser().parse(filename, data)


def test_a_tenant_filtered_search_returns_only_that_tenants_chunks(pipeline, embedder) -> None:
    indexing, index, sections = pipeline
    northwind, contoso = uuid4(), uuid4()
    documents = [
        upload(northwind, "leave.docx", docx("Annual leave", ["Everyone gets 25 days of leave."])),
        upload(northwind, "hours.pdf", pdf(["Office hours", "The office opens at 9 every day."])),
        # The other tenant has a near-identical answer to the same question.
        upload(contoso, "leave.docx", docx("Annual leave", ["Staff get 30 days of leave."])),
    ]
    for event, parsed in documents:
        assert indexing.index(event, parsed) >= 1

    question = embedder.embed_query("How many days of annual leave do we get?")
    hits = index.search(northwind, question, limit=10)

    northwind_ids = {event.document_id for event, _ in documents[:2]}
    assert hits, "the tenant's documents are found"
    assert {hit.document_id for hit in hits} <= northwind_ids
    assert hits[0].filename == "leave.docx"
    assert "25 days" in hits[0].text
    assert hits[0].heading_path == ("Annual leave",)
    (section,) = sections.find(northwind, [hits[0].section_id])
    assert "25 days" in section.content
    assert all("30 days" not in hit.text for hit in hits)
