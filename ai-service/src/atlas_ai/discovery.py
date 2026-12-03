"""Registration with Consul, so the gateway finds instances as lb://ai-service.

Each instance registers with an HTTP health check on /health. Consul only hands out instances
whose check passes, so the gateway stops sending requests to one that is down or unhealthy, and
an instance that stays critical is removed after a minute. One missed check is tolerated: under a
burst of load /health can miss its deadline, and dropping a busy instance (perhaps the only one)
would turn slow answers into failed ones.
"""

import logging
import socket
import uuid

import httpx2 as httpx

logger = logging.getLogger(__name__)


def outbound_address() -> str:
    """The address this machine uses to reach other hosts (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("10.255.255.255", 1))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class ConsulRegistration:
    def __init__(
        self,
        consul_url: str,
        service_name: str,
        address: str,
        port: int,
        instance_id: str | None = None,
        check_interval: str = "5s",
    ) -> None:
        self._client = httpx.Client(base_url=consul_url, timeout=5)
        self.service_name = service_name
        self.address = address
        self.port = port
        self.instance_id = instance_id or f"{service_name}-{port}-{uuid.uuid4().hex[:8]}"
        self._interval = check_interval

    def register(self) -> None:
        self._client.put(
            "/v1/agent/service/register",
            json={
                "ID": self.instance_id,
                "Name": self.service_name,
                "Address": self.address,
                "Port": self.port,
                "Tags": ["python", "fastapi"],
                "Check": {
                    "HTTP": f"http://{self.address}:{self.port}/health",
                    "Interval": self._interval,
                    "Timeout": "2s",
                    "FailuresBeforeCritical": 2,
                    "DeregisterCriticalServiceAfter": "1m",
                },
            },
        ).raise_for_status()
        logger.info(
            "Registered %s as %s at %s:%d",
            self.service_name,
            self.instance_id,
            self.address,
            self.port,
        )

    def deregister(self) -> None:
        try:
            self._client.put(f"/v1/agent/service/deregister/{self.instance_id}").raise_for_status()
            logger.info("Deregistered %s", self.instance_id)
        except httpx.HTTPError as error:
            logger.warning("Couldn't deregister %s: %s", self.instance_id, error)
        finally:
            self._client.close()
