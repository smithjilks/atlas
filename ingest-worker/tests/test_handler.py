import hashlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from atlas_ingest.events import DocumentUploaded, Envelope
from atlas_ingest.handler import UploadHandler
from atlas_ingest.ingestion import Parsed
from atlas_ingest.ledger import Processed
from atlas_ingest.parsing import UnparseableDocumentError


class MemoryLedger:
    def __init__(self) -> None:
        self.rows: dict[tuple[UUID, str], Processed] = {}

    def is_processed(self, document_id: UUID, content_hash: str) -> bool:
        return (document_id, content_hash) in self.rows

    def record(self, processed: Processed) -> None:
        self.rows.setdefault((processed.document_id, processed.content_hash), processed)


class CountingIngestion:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    def ingest(self, event: DocumentUploaded) -> Parsed:
        self.calls += 1
        if self.error:
            raise self.error
        return Parsed(f"parsed/{event.content_hash}", 1, 10)


def delivery(event_id: str = "evt-1", content: bytes = b"file") -> Envelope:
    event = DocumentUploaded(
        version=1,
        documentId=UUID("01a23390-0749-7611-9451-da0dd7b93da0"),
        tenantId=uuid4(),
        filename="a.pdf",
        contentType="application/pdf",
        sizeBytes=len(content),
        contentHash=hashlib.sha256(content).hexdigest(),
        storageKey="k",
        uploadedAt=datetime.now(UTC),
    )
    return Envelope(
        "t",
        0,
        0,
        str(event.document_id),
        event_id,
        "DocumentUploaded",
        None,
        event.model_dump_json(by_alias=True).encode(),
    )


def test_a_redelivered_event_is_processed_once() -> None:
    ingestion, ledger = CountingIngestion(), MemoryLedger()
    handler = UploadHandler(ingestion, ledger)

    handler(delivery("evt-1"))
    handler(delivery("evt-1"))

    assert ingestion.calls == 1
    (row,) = ledger.rows.values()
    assert row.outcome == "PARSED"
    assert row.event_id == "evt-1"
    assert row.parsed_key.startswith("parsed/")


def test_new_content_for_the_same_document_is_processed_again() -> None:
    ingestion, ledger = CountingIngestion(), MemoryLedger()
    handler = UploadHandler(ingestion, ledger)

    handler(delivery(content=b"v1"))
    handler(delivery(content=b"v2"))

    assert ingestion.calls == 2


def test_an_unparseable_document_is_recorded_as_failed_and_not_retried() -> None:
    ingestion = CountingIngestion(UnparseableDocumentError("corrupt"))
    ledger = MemoryLedger()
    handler = UploadHandler(ingestion, ledger)

    handler(delivery())
    handler(delivery())

    assert ingestion.calls == 1
    (row,) = ledger.rows.values()
    assert (row.outcome, row.failure_reason) == ("FAILED", "corrupt")


def test_other_errors_propagate_and_record_nothing() -> None:
    ledger = MemoryLedger()

    with pytest.raises(ConnectionError):
        UploadHandler(CountingIngestion(ConnectionError("storage down")), ledger)(delivery())

    assert ledger.rows == {}
