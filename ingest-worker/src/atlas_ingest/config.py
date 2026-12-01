"""Worker configuration, read from environment variables (twelve-factor)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ATLAS_INGEST_", env_file=".env", extra="ignore")

    service_name: str = "ingest-worker"
    environment: str = "local"
    log_level: str = "INFO"

    # Kafka. Every worker instance joins one consumer group, so each event is handled by one of
    # them; partitions are spread across the instances.
    kafka_bootstrap_servers: str = "localhost:29092"
    kafka_group_id: str = "atlas-ingest"
    document_events_topic: str = "atlas.document.events"
    poll_timeout_seconds: float = 1.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
