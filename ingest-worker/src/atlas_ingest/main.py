"""Worker entry point: consumes document events until stopped."""

import logging
import signal

from neo4j import GraphDatabase
from qdrant_client import QdrantClient

from atlas_ingest import telemetry
from atlas_ingest.config import Settings, get_settings
from atlas_ingest.dead_letters import DeadLetters
from atlas_ingest.dispatch import EventDispatcher
from atlas_ingest.embeddings import Bm25Encoder, Embedder, SentenceTransformerEmbedder
from atlas_ingest.entities import EntityResolver
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.graph import GraphIndexing, Neo4jGraphStore
from atlas_ingest.handler import UploadHandler
from atlas_ingest.index_versions import AliasTargets, EmbedderCache, IndexVersions
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.ingestion import DocumentIngestion
from atlas_ingest.kafka_consumer import EventConsumer, MessageSource, kafka_source
from atlas_ingest.ledger import Ledger, PostgresLedger, migrate
from atlas_ingest.models import CoreTenantModels, TextModelFactory
from atlas_ingest.parsing import DoclingParser
from atlas_ingest.publisher import EventPublisher, KafkaPublisher
from atlas_ingest.sections import PostgresSectionStore, SectionStore
from atlas_ingest.storage import S3ObjectStore

logger = logging.getLogger(__name__)


def build_ingestion(settings: Settings, sections: SectionStore) -> DocumentIngestion:
    store = S3ObjectStore(
        settings.s3_bucket,
        settings.s3_endpoint,
        settings.s3_region,
        settings.s3_access_key,
        settings.s3_secret_key,
    )
    embedders = EmbedderCache(
        lambda model: SentenceTransformerEmbedder(model, batch_size=settings.embedding_batch_size)
    )
    # Chunks are sized with the configured model's tokenizer whichever version they go to, so
    # every version holds the same chunks.
    embedder = embedders(settings.embedding_model)
    client = QdrantClient(url=settings.qdrant_url)
    versions = IndexVersions(client, settings.qdrant_collection, settings.embedding_model)
    versions.bootstrap(embedder.dimension)
    indexing = DocumentIndexing(
        embedder.tokenizer(),
        Bm25Encoder(settings.sparse_model),
        sections,
        AliasTargets(client, versions, embedders),
        settings.chunk_max_tokens,
        settings.chunk_overlap,
        settings.parent_max_tokens,
        build_graph(settings, embedder),
    )
    import redis

    from atlas_ingest.corpus import RedisCorpusVersions

    corpus = RedisCorpusVersions(
        redis.Redis(host=settings.redis_host, port=settings.redis_port, socket_timeout=2.0)
    )
    return DocumentIngestion(store, DoclingParser(ocr=settings.parse_ocr), indexing, corpus)


def build_graph(settings: Settings, embedder: Embedder) -> GraphIndexing | None:
    if not settings.neo4j_url:
        logger.info("No Neo4j configured; documents get no knowledge graph")
        return None
    driver = GraphDatabase.driver(
        settings.neo4j_url, auth=(settings.neo4j_user, settings.neo4j_password)
    )
    store = Neo4jGraphStore(driver)
    store.ensure_schema()
    return GraphIndexing(
        CoreTenantModels(settings.core_url, settings.worker_token),
        TextModelFactory(
            settings.extraction_max_tokens,
            settings.model_timeout_seconds,
            settings.allowed_ollama_hosts,
        ),
        store,
        EntityResolver(embedder, store, settings.entity_similarity),
        concurrency=settings.extraction_concurrency,
    )


def build_consumer(
    settings: Settings,
    ingestion: DocumentIngestion,
    ledger: Ledger,
    publisher: EventPublisher,
    source: MessageSource | None = None,
) -> EventConsumer:
    dead_letters = DeadLetters(publisher, settings.dead_letter_topic)
    handler = UploadHandler(
        ingestion, ledger, publisher, settings.document_status_topic, dead_letters
    )
    dispatcher = EventDispatcher({DocumentUploaded.EVENT_TYPE: handler})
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
    tracing = (
        telemetry.configure(
            settings.service_name,
            settings.environment,
            settings.otlp_traces_endpoint,
            settings.langfuse,
        )
        if settings.tracing_enabled
        else None
    )
    migrate(settings.migrations_url)
    ledger = PostgresLedger(settings.database_conninfo)
    sections = PostgresSectionStore(settings.database_conninfo)
    publisher = KafkaPublisher(settings.kafka_bootstrap_servers)
    consumer = build_consumer(settings, build_ingestion(settings, sections), ledger, publisher)
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: consumer.stop())
    try:
        consumer.run()
    finally:
        ledger.close()
        sections.close()
        if tracing is not None:
            tracing.shutdown()


if __name__ == "__main__":
    main()
