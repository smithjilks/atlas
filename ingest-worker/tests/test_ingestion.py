import hashlib
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from atlas_ingest.events import DocumentUploaded
from atlas_ingest.ingestion import DocumentIngestion, parsed_key
from atlas_ingest.parsing import ParsedDocument, UnparseableDocumentError


class MemoryStore:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = dict(objects)
        self.types: dict[str, str] = {}

    def get(self, key: str) -> bytes:
        return self.objects[key]

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self.objects[key] = data
        self.types[key] = content_type


class StubParser:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.parsed: list[str] = []

    def parse(self, filename: str, data: bytes) -> ParsedDocument:
        if self.error:
            raise self.error
        self.parsed.append(filename)
        return ParsedDocument(page_count=2, text_length=len(data), docling_json=b'{"doc": 1}')


def uploaded(data: bytes, storage_key: str = "tenants/t/documents/h") -> DocumentUploaded:
    return DocumentUploaded(
        version=1,
        documentId=uuid4(),
        tenantId=uuid4(),
        filename="report.pdf",
        contentType="application/pdf",
        sizeBytes=len(data),
        contentHash=hashlib.sha256(data).hexdigest(),
        storageKey=storage_key,
        uploadedAt=datetime.now(UTC),
    )


def test_parses_the_stored_file_and_stores_the_result_by_content_hash() -> None:
    event = uploaded(b"%PDF bytes")
    store = MemoryStore({event.storage_key: b"%PDF bytes"})
    parser = StubParser()

    result = DocumentIngestion(store, parser).ingest(event)

    assert parser.parsed == ["report.pdf"]
    expected = f"tenants/{event.tenant_id}/parsed/{event.content_hash}.docling.json"
    assert result.parsed_key == expected
    assert result.parsed_key == parsed_key(event)
    assert (result.page_count, result.text_length) == (2, 10)
    assert store.objects[result.parsed_key] == b'{"doc": 1}'
    assert store.types[result.parsed_key] == "application/json"


def test_refuses_bytes_that_do_not_match_the_uploaded_hash() -> None:
    event = uploaded(b"original")
    store = MemoryStore({event.storage_key: b"tampered"})

    with pytest.raises(UnparseableDocumentError, match="hash"):
        DocumentIngestion(store, StubParser()).ingest(event)


def test_parse_failures_propagate_and_nothing_is_stored() -> None:
    event = uploaded(b"junk")
    store = MemoryStore({event.storage_key: b"junk"})

    with pytest.raises(UnparseableDocumentError):
        DocumentIngestion(store, StubParser(UnparseableDocumentError("bad"))).ingest(event)

    assert list(store.objects) == [event.storage_key]


def test_storage_errors_propagate_for_a_retry() -> None:
    event = uploaded(b"x")

    with pytest.raises(KeyError):
        DocumentIngestion(MemoryStore({}), StubParser()).ingest(event)


class CountingIndexing:
    def index(self, event, parsed) -> int:
        return 3


class Versions:
    def __init__(self) -> None:
        self.bumped: list = []

    def bump(self, tenant_id) -> None:
        self.bumped.append(tenant_id)


def test_indexing_a_document_retires_the_workspace_s_cached_answers() -> None:
    event = uploaded(b"%PDF bytes")
    versions = Versions()
    DocumentIngestion(
        MemoryStore({event.storage_key: b"%PDF bytes"}), StubParser(), CountingIndexing(), versions
    ).ingest(event)
    assert versions.bumped == [event.tenant_id]


def test_a_failed_parse_leaves_cached_answers_alone() -> None:
    event = uploaded(b"%PDF bytes")
    versions = Versions()
    ingestion = DocumentIngestion(
        MemoryStore({event.storage_key: b"%PDF bytes"}),
        StubParser(UnparseableDocumentError("broken")),
        CountingIndexing(),
        versions,
    )
    with pytest.raises(UnparseableDocumentError):
        ingestion.ingest(event)
    assert versions.bumped == []


def test_redis_being_down_does_not_fail_indexing() -> None:
    from atlas_ingest.corpus import RedisCorpusVersions

    class Down:
        def incr(self, key):
            raise ConnectionError("redis is down")

    RedisCorpusVersions(Down()).bump(uuid4())
