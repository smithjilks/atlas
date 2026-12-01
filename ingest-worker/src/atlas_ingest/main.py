"""Worker entry point: consumes document events until stopped."""

import logging
import signal

from atlas_ingest.config import Settings, get_settings
from atlas_ingest.dispatch import EventDispatcher
from atlas_ingest.events import DocumentUploaded, Envelope
from atlas_ingest.kafka_consumer import EventConsumer, MessageSource, kafka_source

logger = logging.getLogger(__name__)


def log_upload(envelope: Envelope) -> None:
    event = DocumentUploaded.model_validate_json(envelope.payload)
    logger.info(
        "Document %s (%s, %d bytes) uploaded to tenant %s",
        event.document_id,
        event.filename,
        event.size_bytes,
        event.tenant_id,
    )


def build_consumer(settings: Settings, source: MessageSource | None = None) -> EventConsumer:
    dispatcher = EventDispatcher({DocumentUploaded.EVENT_TYPE: log_upload})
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
    consumer = build_consumer(settings)
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: consumer.stop())
    consumer.run()


if __name__ == "__main__":
    main()
