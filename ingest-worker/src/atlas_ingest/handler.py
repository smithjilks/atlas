"""Handling DocumentUploaded events, idempotently."""

import logging
import uuid
from datetime import UTC, datetime

from atlas_ingest.events import DocumentStatusChanged, DocumentUploaded, Envelope
from atlas_ingest.ingestion import DocumentIngestion
from atlas_ingest.ledger import Ledger, Processed
from atlas_ingest.parsing import UnparseableDocumentError
from atlas_ingest.publisher import EventPublisher

logger = logging.getLogger(__name__)


class UploadHandler:
    """Parses each uploaded document once and tells core what became of it.

    Kafka delivers at least once, so the same event can arrive again (after a crash, or a
    rebalance before the offset was committed). For each delivery the handler:

    1. skips the document version if the ledger says it is done;
    2. parses it (repeatable: the output overwrites the same object);
    3. publishes a DocumentStatusChanged event and waits for Kafka to acknowledge it;
    4. records the version in the ledger.

    A crash between any two steps repeats the earlier ones on redelivery instead of losing them;
    core may then see the same status twice, which it ignores.

    A file that can't be parsed is reported as FAILED and recorded, so it isn't retried. Any
    other error propagates: nothing is recorded, the offset isn't committed and the event is
    delivered again.
    """

    def __init__(
        self,
        ingestion: DocumentIngestion,
        ledger: Ledger,
        publisher: EventPublisher,
        status_topic: str,
    ) -> None:
        self._ingestion = ingestion
        self._ledger = ledger
        self._publisher = publisher
        self._status_topic = status_topic

    def __call__(self, envelope: Envelope) -> None:
        event = DocumentUploaded.model_validate_json(envelope.payload)
        if self._ledger.is_processed(event.document_id, event.content_hash):
            logger.info("Document %s already processed; skipping", event.document_id)
            return
        try:
            parsed = self._ingestion.ingest(event)
        except UnparseableDocumentError as error:
            logger.error("Document %s can't be parsed: %s", event.document_id, error)
            self._failed(event, envelope, str(error))
            return
        self._publish_status(event, "PARSED", page_count=parsed.page_count or None)
        self._ledger.record(_processed(event, envelope, "PARSED", key=parsed.parsed_key))

    def _failed(self, event: DocumentUploaded, envelope: Envelope, reason: str) -> None:
        self._publish_status(event, "FAILED", reason=reason)
        self._ledger.record(_processed(event, envelope, "FAILED", reason=reason))

    def _publish_status(self, event: DocumentUploaded, status, page_count=None, reason=None):
        news = DocumentStatusChanged(
            document_id=event.document_id,
            tenant_id=event.tenant_id,
            content_hash=event.content_hash,
            status=status,
            page_count=page_count,
            reason=reason,
            occurred_at=datetime.now(UTC),
        )
        self._publisher.publish(
            self._status_topic,
            key=str(event.document_id),
            value=news.to_json(),
            headers={
                "id": str(uuid.uuid4()),
                "eventType": DocumentStatusChanged.EVENT_TYPE,
                "tenantId": str(event.tenant_id),
            },
        )


def _processed(event, envelope, outcome, key=None, reason=None) -> Processed:
    return Processed(
        document_id=event.document_id,
        content_hash=event.content_hash,
        tenant_id=event.tenant_id,
        event_id=envelope.event_id,
        outcome=outcome,
        parsed_key=key,
        failure_reason=reason,
    )
