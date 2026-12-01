import logging

import pytest

from atlas_ingest.config import Settings
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.ingestion import Parsed
from atlas_ingest.main import build_consumer
from atlas_ingest.parsing import UnparseableDocumentError
from tests.fakes import FakeMessage, FakeSource

PAYLOAD = (
    b'{"version": 1, "documentId": "01a23390-0749-7611-9451-da0dd7b93da0",'
    b' "tenantId": "01a23390-052a-7259-b78c-6cb4c66e743d", "filename": "a.pdf",'
    b' "contentType": "application/pdf", "sizeBytes": 3, "contentHash": "ab",'
    b' "storageKey": "k", "uploadedAt": "2026-12-01T21:43:26Z"}'
)


class RecordingIngestion:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.ingested: list[DocumentUploaded] = []

    def ingest(self, event: DocumentUploaded) -> Parsed:
        self.ingested.append(event)
        if self.error:
            raise self.error
        return Parsed("parsed-key", 1, 10)


def run(ingestion: RecordingIngestion) -> FakeSource:
    message = FakeMessage(value_=PAYLOAD, headers_=[("eventType", b"DocumentUploaded")])
    source = FakeSource([message])
    consumer = build_consumer(Settings(document_events_topic="docs"), ingestion, source)
    source.on_empty = consumer.stop
    consumer.run()
    return source


def test_ingests_document_uploaded_events() -> None:
    ingestion = RecordingIngestion()

    source = run(ingestion)

    assert source.subscribed == ["docs"]
    assert [str(e.document_id) for e in ingestion.ingested] == [
        "01a23390-0749-7611-9451-da0dd7b93da0"
    ]
    assert source.committed == [0]


def test_an_unparseable_document_is_logged_and_skipped(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR):
        source = run(RecordingIngestion(UnparseableDocumentError("corrupt")))

    assert "can't be parsed: corrupt" in caplog.text
    assert source.committed == [0]


def test_other_errors_stop_the_worker_without_committing() -> None:
    with pytest.raises(ConnectionError):
        run(RecordingIngestion(ConnectionError("storage down")))
