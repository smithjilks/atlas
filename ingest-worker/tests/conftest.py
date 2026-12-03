import os
import socket
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy, LogMessageWaitStrategy

# Tests install their own tracer provider; a developer's .env turning tracing on mustn't send
# spans anywhere. Environment variables win over .env.
os.environ["ATLAS_TRACING_ENABLED"] = "false"

KAFKA_IMAGE = "apache/kafka:4.1.1"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def kafka_bootstrap() -> Iterator[str]:
    """A single-node Kafka (KRaft), the same image as compose.

    Kafka tells clients which address to reconnect to, so the host port must be known before the
    broker starts: pick a free one and map it to the same port inside the container.
    """
    port = _free_port()
    container = (
        DockerContainer(KAFKA_IMAGE)
        .with_bind_ports(port, port)
        .with_env("KAFKA_NODE_ID", "1")
        .with_env("KAFKA_PROCESS_ROLES", "broker,controller")
        .with_env("KAFKA_CONTROLLER_QUORUM_VOTERS", "1@localhost:9093")
        .with_env("KAFKA_CONTROLLER_LISTENER_NAMES", "CONTROLLER")
        .with_env("KAFKA_LISTENERS", f"PLAINTEXT://:{port},CONTROLLER://:9093")
        .with_env("KAFKA_ADVERTISED_LISTENERS", f"PLAINTEXT://localhost:{port}")
        .with_env(
            "KAFKA_LISTENER_SECURITY_PROTOCOL_MAP", "PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT"
        )
        .with_env("KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR", "1")
        .with_env("KAFKA_TRANSACTION_STATE_LOG_REPLICATION_FACTOR", "1")
        .with_env("KAFKA_TRANSACTION_STATE_LOG_MIN_ISR", "1")
        .with_env("KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS", "0")
        .waiting_for(LogMessageWaitStrategy("Kafka Server started").with_startup_timeout(90))
    )
    with container:
        yield f"localhost:{port}"


OBJECT_STORE_IMAGE = "rustfs/rustfs:1.0.7"
S3_ACCESS_KEY = "atlas-test"
S3_SECRET_KEY = "atlas-test-secret"


@pytest.fixture(scope="session")
def s3_endpoint() -> Iterator[str]:
    """RustFS, the S3-compatible store compose runs."""
    container = (
        DockerContainer(OBJECT_STORE_IMAGE)
        .with_env("RUSTFS_ACCESS_KEY", S3_ACCESS_KEY)
        .with_env("RUSTFS_SECRET_KEY", S3_SECRET_KEY)
        .with_env("RUSTFS_VOLUMES", "/data")
        .with_env("RUSTFS_ADDRESS", ":9000")
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/health").with_startup_timeout(60))
    )
    with container:
        yield f"http://{container.get_container_host_ip()}:{container.get_exposed_port(9000)}"


POSTGRES_IMAGE = "postgres:18-alpine"
INGEST_USER = "atlas_ingest"
INGEST_PASSWORD = "atlas-ingest-test-password"
INIT_SCRIPT = Path(__file__).resolve().parents[2] / "infra/postgres/init/30-ingest.sh"


@dataclass(frozen=True)
class Database:
    host: str
    port: int
    name: str
    owner: str
    owner_password: str


@pytest.fixture(scope="session")
def database() -> Iterator[Database]:
    """Postgres as compose sets it up: the same image and the worker's init script."""
    container = (
        DockerContainer(POSTGRES_IMAGE)
        .with_env("POSTGRES_DB", "atlas")
        .with_env("POSTGRES_USER", "atlas")
        .with_env("POSTGRES_PASSWORD", "atlas")
        .with_env("POSTGRES_INGEST_USER", INGEST_USER)
        .with_env("POSTGRES_INGEST_PASSWORD", INGEST_PASSWORD)
        .with_volume_mapping(str(INIT_SCRIPT), "/docker-entrypoint-initdb.d/30-ingest.sh", "ro")
        .with_exposed_ports(5432)
        .waiting_for(
            # The server restarts once after the init scripts, so wait for the second start.
            LogMessageWaitStrategy(
                "database system is ready to accept connections"
            ).with_startup_timeout(60)
        )
    )
    with container:
        db = Database(
            container.get_container_host_ip(),
            int(container.get_exposed_port(5432)),
            "atlas",
            "atlas",
            "atlas",
        )
        _wait_for_ingest_role(db)
        yield db


def _wait_for_ingest_role(db: Database) -> None:
    import psycopg

    deadline = time.monotonic() + 60
    while True:
        try:
            with psycopg.connect(
                host=db.host,
                port=db.port,
                dbname=db.name,
                user=INGEST_USER,
                password=INGEST_PASSWORD,
                connect_timeout=2,
            ):
                return
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


QDRANT_IMAGE = "qdrant/qdrant:v1.20.2"


@pytest.fixture(scope="session")
def qdrant_url() -> Iterator[str]:
    """Qdrant, the compose image."""
    import urllib.request

    container = DockerContainer(QDRANT_IMAGE).with_exposed_ports(6333)
    with container:
        url = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(6333)}"
        deadline = time.monotonic() + 60
        while True:
            try:
                with urllib.request.urlopen(f"{url}/readyz", timeout=2) as response:
                    if response.status == 200:
                        break
            except OSError:
                if time.monotonic() > deadline:
                    raise
            time.sleep(0.5)
        yield url


NEO4J_IMAGE = "neo4j:5.26-community"
NEO4J_PASSWORD = "atlas-test-password"


@pytest.fixture(scope="session")
def neo4j_url() -> Iterator[str]:
    """Neo4j, the same image as compose's graph profile."""
    container = (
        DockerContainer(NEO4J_IMAGE)
        .with_exposed_ports(7687)
        .with_env("NEO4J_AUTH", f"neo4j/{NEO4J_PASSWORD}")
        .waiting_for(LogMessageWaitStrategy("Started.").with_startup_timeout(120))
    )
    with container:
        yield f"bolt://{container.get_container_host_ip()}:{container.get_exposed_port(7687)}"
