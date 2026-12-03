import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx2 as httpx
import pytest
from testcontainers.core.container import DockerContainer

# Tests install their own tracer provider; a developer's .env turning tracing on mustn't send
# spans anywhere. Environment variables win over .env.
os.environ["ATLAS_TRACING_ENABLED"] = "false"

QDRANT_IMAGE = "qdrant/qdrant:v1.20.2"
CONSUL_IMAGE = "hashicorp/consul:1.22.7"


def _wait_for(url: str, ready, timeout: float = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if ready(httpx.get(url, timeout=2)):
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"{url} didn't become ready")


@pytest.fixture(scope="session")
def qdrant_url():
    with DockerContainer(QDRANT_IMAGE).with_exposed_ports(6333) as container:
        url = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(6333)}"
        _wait_for(f"{url}/readyz", lambda r: r.status_code == 200)
        yield url


@pytest.fixture(scope="session")
def consul_url():
    container = (
        DockerContainer(CONSUL_IMAGE)
        .with_command("agent -dev -client=0.0.0.0")
        .with_exposed_ports(8500)
        # Lets Consul's health checks reach servers the tests start on this machine.
        .with_kwargs(extra_hosts={"host.docker.internal": "host-gateway"})
    )
    with container:
        url = f"http://{container.get_container_host_ip()}:{container.get_exposed_port(8500)}"
        _wait_for(f"{url}/v1/status/leader", lambda r: r.status_code == 200 and r.text.strip('"'))
        yield url


NEO4J_IMAGE = "neo4j:5.26-community"
NEO4J_PASSWORD = "atlas-test-password"


@pytest.fixture(scope="session")
def neo4j_url():
    """Neo4j, the same image as compose's graph profile."""
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    container = (
        DockerContainer(NEO4J_IMAGE)
        .with_exposed_ports(7687)
        .with_env("NEO4J_AUTH", f"neo4j/{NEO4J_PASSWORD}")
        .waiting_for(LogMessageWaitStrategy("Started.").with_startup_timeout(120))
    )
    with container:
        yield f"bolt://{container.get_container_host_ip()}:{container.get_exposed_port(7687)}"


POSTGRES_IMAGE = "postgres:18-alpine"
AGENT_INIT = Path(__file__).resolve().parents[2] / "infra/postgres/init/40-agent.sh"


@dataclass(frozen=True)
class AgentDatabase:
    host: str
    port: int
    owner: str  # conninfo for the owner role (migrations, sample data, tickets, saved runs)
    reader: str  # conninfo for the SQL tool's read-only role


@pytest.fixture(scope="session")
def agent_db() -> AgentDatabase:
    """Postgres as compose sets it up for the assistant: the same image, and the repo's init
    script creating the owner and read-only roles; then the AI service's migrations."""
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    from atlas_ai.agent import store

    container = (
        DockerContainer(POSTGRES_IMAGE)
        .with_exposed_ports(5432)
        .with_env("POSTGRES_USER", "atlas")
        .with_env("POSTGRES_PASSWORD", "atlas")
        .with_env("POSTGRES_DB", "atlas")
        .with_env("POSTGRES_AGENT_USER", "atlas_agent")
        .with_env("POSTGRES_AGENT_PASSWORD", "agent-password")
        .with_env("POSTGRES_AGENT_READER_USER", "atlas_agent_reader")
        .with_env("POSTGRES_AGENT_READER_PASSWORD", "reader-password")
        .with_volume_mapping(str(AGENT_INIT), "/docker-entrypoint-initdb.d/40-agent.sh", "ro")
        .waiting_for(
            LogMessageWaitStrategy(
                "database system is ready to accept connections"
            ).with_startup_timeout(60)
        )
    )
    with container:
        host, port = container.get_container_host_ip(), int(container.get_exposed_port(5432))
        conn = f"host={host} port={port} dbname=atlas"
        owner = f"{conn} user=atlas_agent password=agent-password"
        for _ in range(60):  # the entrypoint restarts Postgres once after running init scripts
            try:
                store.migrate(host, port, "atlas", "atlas_agent", "agent-password")
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise TimeoutError("Postgres didn't accept the agent role")
        yield AgentDatabase(
            host, port, owner, f"{conn} user=atlas_agent_reader password=reader-password"
        )


REDIS_IMAGE = "redis:8.8-alpine"


@pytest.fixture(scope="session")
def redis_client():
    """Redis as compose runs it (vector sets need Redis 8)."""
    import redis
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    container = (
        DockerContainer(REDIS_IMAGE)
        .with_exposed_ports(6379)
        .waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    )
    with container:
        client = redis.Redis(
            host=container.get_container_host_ip(), port=int(container.get_exposed_port(6379))
        )
        yield client
        client.close()
