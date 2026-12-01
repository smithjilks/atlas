import logging

import pytest

from atlas_ingest.config import Settings
from atlas_ingest.main import build_consumer
from tests.fakes import FakeMessage, FakeSource

PAYLOAD = (
    b'{"version": 1, "documentId": "01a23390-0749-7611-9451-da0dd7b93da0",'
    b' "tenantId": "01a23390-052a-7259-b78c-6cb4c66e743d", "filename": "a.pdf",'
    b' "contentType": "application/pdf", "sizeBytes": 3, "contentHash": "ab",'
    b' "storageKey": "k", "uploadedAt": "2026-12-01T21:43:26Z"}'
)


def test_handles_document_uploaded_events(caplog: pytest.LogCaptureFixture) -> None:
    message = FakeMessage(value_=PAYLOAD, headers_=[("eventType", b"DocumentUploaded")])
    source = FakeSource([message])
    consumer = build_consumer(Settings(document_events_topic="docs"), source)
    source.on_empty = consumer.stop

    with caplog.at_level(logging.INFO):
        consumer.run()

    assert source.subscribed == ["docs"]
    assert "Document 01a23390-0749-7611-9451-da0dd7b93da0 (a.pdf, 3 bytes)" in caplog.text
    assert source.committed == [0]
