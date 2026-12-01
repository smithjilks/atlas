import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from atlas_ingest.dead_letters import DeadLetters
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


class RecordingPublisher:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.sent: list[tuple[str, str | None, dict, dict[str, str]]] = []

    def publish(self, topic: str, key: str | None, value: bytes, headers: dict[str, str]) -> None:
        if self.error:
            raise self.error
        decoded = json.loads(value) if topic == "status" else value
        self.sent.append((topic, key, decoded, headers))

    def statuses(self) -> list[str]:
        return [value["status"] for topic, _, value, _ in self.sent if topic == "status"]

    def dead_letters(self) -> list[tuple]:
        return [sent for sent in self.sent if sent[0] == "dlq"]


def handler_for(ingestion, ledger, publisher=None) -> UploadHandler:
    publisher = publisher or RecordingPublisher()
    return UploadHandler(ingestion, ledger, publisher, "status", DeadLetters(publisher, "dlq"))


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
    handler = handler_for(ingestion, ledger)

    handler(delivery("evt-1"))
    handler(delivery("evt-1"))

    assert ingestion.calls == 1
    (row,) = ledger.rows.values()
    assert row.outcome == "PARSED"
    assert row.event_id == "evt-1"
    assert row.parsed_key.startswith("parsed/")


def test_new_content_for_the_same_document_is_processed_again() -> None:
    ingestion, ledger = CountingIngestion(), MemoryLedger()
    handler = handler_for(ingestion, ledger)

    handler(delivery(content=b"v1"))
    handler(delivery(content=b"v2"))

    assert ingestion.calls == 2


def test_an_unparseable_document_is_recorded_as_failed_and_not_retried() -> None:
    ingestion = CountingIngestion(UnparseableDocumentError("corrupt"))
    ledger = MemoryLedger()
    handler = handler_for(ingestion, ledger)

    handler(delivery())
    handler(delivery())

    assert ingestion.calls == 1
    (row,) = ledger.rows.values()
    assert (row.outcome, row.failure_reason) == ("FAILED", "corrupt")


def test_other_errors_propagate_and_record_nothing() -> None:
    ledger = MemoryLedger()

    with pytest.raises(ConnectionError):
        handler_for(CountingIngestion(ConnectionError("storage down")), ledger)(delivery())

    assert ledger.rows == {}


def test_reports_a_parsed_document_to_core() -> None:
    publisher = RecordingPublisher()
    envelope = delivery()

    handler_for(CountingIngestion(), MemoryLedger(), publisher)(envelope)

    ((topic, key, value, headers),) = publisher.sent
    assert (topic, key) == ("status", "01a23390-0749-7611-9451-da0dd7b93da0")
    assert value["status"] == "PARSED"
    assert value["pageCount"] == 1
    assert value["contentHash"] == hashlib.sha256(b"file").hexdigest()
    assert headers["eventType"] == "DocumentStatusChanged"
    assert headers["tenantId"] == value["tenantId"]


def test_reports_a_failed_document_with_its_reason() -> None:
    publisher = RecordingPublisher()

    handler_for(CountingIngestion(UnparseableDocumentError("corrupt")), MemoryLedger(), publisher)(
        delivery()
    )

    (_, _, value, _), dead_letter = publisher.sent
    assert (value["status"], value["reason"]) == ("FAILED", "corrupt")
    assert dead_letter[0] == "dlq"


def test_nothing_is_recorded_until_kafka_has_the_news() -> None:
    ledger = MemoryLedger()

    with pytest.raises(ConnectionError):
        handler_for(CountingIngestion(), ledger, RecordingPublisher(ConnectionError("down")))(
            delivery()
        )

    assert ledger.rows == {}


def test_a_corrupt_file_lands_in_the_dead_letter_topic_once() -> None:
    publisher = RecordingPublisher()
    handler = handler_for(
        CountingIngestion(UnparseableDocumentError("bad xref")), MemoryLedger(), publisher
    )
    envelope = delivery("evt-9")

    handler(envelope)
    handler(envelope)

    ((topic, key, value, headers),) = publisher.dead_letters()
    assert (topic, key, value) == ("dlq", envelope.key, envelope.payload)
    assert headers["id"] == "evt-9"
    assert headers["eventType"] == "DocumentUploaded"
    assert headers["dlq.topic"] == "t"
    assert (headers["dlq.partition"], headers["dlq.offset"]) == ("0", "0")
    assert headers["dlq.error"] == "UnparseableDocumentError"
    assert headers["dlq.reason"] == "bad xref"
    assert "dlq.at" in headers


def test_an_event_that_breaks_the_contract_is_dead_lettered_not_retried() -> None:
    publisher, ledger = RecordingPublisher(), MemoryLedger()
    ingestion = CountingIngestion()
    envelope = Envelope("t", 2, 7, "k", "evt-x", "DocumentUploaded", None, b'{"version": 1}')

    handler_for(ingestion, ledger, publisher)(envelope)

    ((_, _, value, headers),) = publisher.dead_letters()
    assert value == b'{"version": 1}'
    assert headers["dlq.error"] == "ValidationError"
    assert (headers["dlq.partition"], headers["dlq.offset"]) == ("2", "7")
    assert ingestion.calls == 0
    assert ledger.rows == {}
