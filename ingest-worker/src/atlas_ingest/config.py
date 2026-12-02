"""Worker configuration, read from environment variables (twelve-factor).

Locally, the repo-root .env is read too, so the worker shares the S3 and database settings that
compose and core use; a .env in this folder overrides it.
"""

from functools import lru_cache
from urllib.parse import quote

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _shared(name: str) -> AliasChoices:
    """Read ``ATLAS_INGEST_<name>``, falling back to the repo-wide ``<name>``."""
    return AliasChoices(f"ATLAS_INGEST_{name}", name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_INGEST_",
        env_file=("../.env", ".env"),
        extra="ignore",
        populate_by_name=True,
    )

    service_name: str = "ingest-worker"
    environment: str = "local"
    log_level: str = "INFO"

    # Kafka. Every worker instance joins one consumer group, so each event is handled by one of
    # them; partitions are spread across the instances.
    kafka_bootstrap_servers: str = "localhost:29092"
    kafka_group_id: str = "atlas-ingest"
    document_events_topic: str = "atlas.document.events"
    # What became of each document, for core.
    document_status_topic: str = "atlas.document.status"
    # Events the worker gave up on, kept for inspection and replay.
    dead_letter_topic: str = "atlas.document.events.dlq"
    poll_timeout_seconds: float = 1.0

    # Object storage (S3 API), where core stores uploads and the worker stores parsed output.
    s3_endpoint: str | None = Field(
        "http://localhost:9000", validation_alias=_shared("S3_ENDPOINT")
    )
    s3_region: str = Field("us-east-1", validation_alias=_shared("S3_REGION"))
    s3_access_key: str = Field("", validation_alias=_shared("S3_ACCESS_KEY"))
    s3_secret_key: str = Field("", validation_alias=_shared("S3_SECRET_KEY"))
    s3_bucket: str = Field("atlas-documents", validation_alias=_shared("S3_BUCKET_DOCUMENTS"))

    # Search: chunks of up to chunk_max_tokens (counted by the embedding model's tokenizer),
    # each repeating chunk_overlap of the one before, in one Qdrant collection for all tenants.
    # Each chunk has a dense vector (embedding_model) and BM25 term weights (sparse_model).
    qdrant_url: str = Field("http://localhost:6333", validation_alias=_shared("QDRANT_URL"))
    qdrant_collection: str = "atlas_chunks"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_batch_size: int = 32
    sparse_model: str = "Qdrant/bm25"
    chunk_max_tokens: int = 500
    chunk_overlap: float = 0.15
    # Sections up to this many tokens are stored whole with each of their chunks.
    parent_max_tokens: int = 1000

    # The worker's own schema ("ingest") in the shared Postgres, reached as its own role.
    postgres_host: str = Field("localhost", validation_alias=_shared("POSTGRES_HOST"))
    postgres_port: int = Field(5432, validation_alias=_shared("POSTGRES_PORT"))
    postgres_db: str = Field("atlas", validation_alias=_shared("POSTGRES_DB"))
    postgres_user: str = Field("atlas_ingest", validation_alias=_shared("POSTGRES_INGEST_USER"))
    postgres_password: str = Field("", validation_alias=_shared("POSTGRES_INGEST_PASSWORD"))

    @property
    def database_conninfo(self) -> str:
        return (
            f"host={self.postgres_host} port={self.postgres_port} dbname={self.postgres_db}"
            f" user={self.postgres_user} password={self.postgres_password}"
        )

    @property
    def migrations_url(self) -> str:
        return (
            f"postgresql+psycopg://{quote(self.postgres_user)}:{quote(self.postgres_password)}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Docling. OCR reads text from scanned pages; it is slow, so it is off unless needed.
    parse_ocr: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
