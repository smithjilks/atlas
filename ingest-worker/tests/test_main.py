from atlas_ingest.config import Settings
from atlas_ingest.main import build_consumer
from tests.fakes import FakeMessage, FakeSource
from tests.test_handler import CountingIngestion, MemoryLedger, RecordingPublisher, delivery


def test_routes_document_uploaded_events_to_the_upload_handler() -> None:
    envelope = delivery()
    message = FakeMessage(value_=envelope.payload, headers_=[("eventType", b"DocumentUploaded")])
    source = FakeSource([message])
    ingestion, ledger = CountingIngestion(), MemoryLedger()
    publisher = RecordingPublisher()
    settings = Settings(
        document_events_topic="docs", document_status_topic="status", dead_letter_topic="dlq"
    )
    consumer = build_consumer(settings, ingestion, ledger, publisher, source)
    source.on_empty = consumer.stop

    consumer.run()

    assert source.subscribed == ["docs"]
    assert ingestion.calls == 1
    assert len(ledger.rows) == 1
    assert publisher.statuses() == ["PARSED"]
    assert source.committed == [0]


def test_settings_build_database_urls() -> None:
    settings = Settings(
        postgres_host="db",
        postgres_port=5433,
        postgres_db="atlas",
        postgres_user="atlas_ingest",
        postgres_password="p@ss word",
    )

    assert (
        settings.migrations_url == "postgresql+psycopg://atlas_ingest:p%40ss%20word@db:5433/atlas"
    )
    assert "host=db port=5433 dbname=atlas user=atlas_ingest" in settings.database_conninfo
