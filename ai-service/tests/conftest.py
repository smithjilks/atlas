import time

import httpx2 as httpx
import pytest
from testcontainers.core.container import DockerContainer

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
