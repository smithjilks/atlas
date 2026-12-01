"""Worker entry point: consumes document events until stopped."""

import logging
import signal

from atlas_ingest.config import Settings, get_settings
from atlas_ingest.dispatch import EventDispatcher
from atlas_ingest.events import DocumentUploaded, Envelope
from atlas_ingest.ingestion import DocumentIngestion
from atlas_ingest.kafka_consumer import EventConsumer, MessageSource, kafka_source
from atlas_ingest.parsing import DoclingParser, UnparseableDocumentError
from atlas_ingest.storage import S3ObjectStore

logger = logging.getLogger(__name__)


class UploadHandler:
    """Handles DocumentUploaded: parses the document. Files that can't be parsed are logged and
    skipped, so one bad file doesn't stop the worker; other errors propagate and are retried."""

    def __init__(self, ingestion: DocumentIngestion) -> None:
        self._ingestion = ingestion

    def __call__(self, envelope: Envelope) -> None:
        event = DocumentUploaded.model_validate_json(envelope.payload)
        try:
            self._ingestion.ingest(event)
        except UnparseableDocumentError as error:
            logger.error("Document %s can't be parsed: %s", event.document_id, error)


def build_ingestion(settings: Settings) -> DocumentIngestion:
    store = S3ObjectStore(
        settings.s3_bucket,
        settings.s3_endpoint,
        settings.s3_region,
        settings.s3_access_key,
        settings.s3_secret_key,
    )
    return DocumentIngestion(store, DoclingParser(ocr=settings.parse_ocr))


def build_consumer(
    settings: Settings, ingestion: DocumentIngestion, source: MessageSource | None = None
) -> EventConsumer:
    dispatcher = EventDispatcher({DocumentUploaded.EVENT_TYPE: UploadHandler(ingestion)})
    return EventConsumer(
        source or kafka_source(settings.kafka_bootstrap_servers, settings.kafka_group_id),
        settings.document_events_topic,
        dispatcher,
        settings.poll_timeout_seconds,
    )


def main(settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logger.info("%s started (environment=%s)", settings.service_name, settings.environment)
    consumer = build_consumer(settings, build_ingestion(settings))
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: consumer.stop())
    consumer.run()


if __name__ == "__main__":
    main()
