"""Handling DocumentUploaded events, idempotently."""

import logging

from atlas_ingest.events import DocumentUploaded, Envelope
from atlas_ingest.ingestion import DocumentIngestion
from atlas_ingest.ledger import Ledger, Processed
from atlas_ingest.parsing import UnparseableDocumentError

logger = logging.getLogger(__name__)


class UploadHandler:
    """Parses each uploaded document once.

    Kafka delivers at least once, so the same event can arrive again (after a crash, or a
    rebalance before the offset was committed). The ledger records each document id and content
    hash once it is done with, and later deliveries are skipped. The record is written after the
    work, so a crash in between repeats the work rather than losing it; the work itself is
    repeatable, since its output overwrites the same object.

    A file that can't be parsed is recorded as failed and skipped, so one bad file doesn't stop
    the worker. Any other error propagates: the offset isn't committed and the event is retried.
    """

    def __init__(self, ingestion: DocumentIngestion, ledger: Ledger) -> None:
        self._ingestion = ingestion
        self._ledger = ledger

    def __call__(self, envelope: Envelope) -> None:
        event = DocumentUploaded.model_validate_json(envelope.payload)
        if self._ledger.is_processed(event.document_id, event.content_hash):
            logger.info("Document %s already processed; skipping", event.document_id)
            return
        try:
            parsed = self._ingestion.ingest(event)
        except UnparseableDocumentError as error:
            logger.error("Document %s can't be parsed: %s", event.document_id, error)
            self._ledger.record(self._processed(event, envelope, "FAILED", reason=str(error)))
            return
        self._ledger.record(self._processed(event, envelope, "PARSED", key=parsed.parsed_key))

    @staticmethod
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
