"""Sending records to core after an answer (guard events, usage) without delaying the answer."""

import logging
from concurrent.futures import ThreadPoolExecutor

import httpx2 as httpx

logger = logging.getLogger(__name__)


class CoreEventSender:
    """Posts JSON to core's internal endpoints from a background thread, with the service token.
    A slow or failing core never holds up an answer; a record that can't be sent is logged."""

    def __init__(self, core_url: str, service_token: str, name: str) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=5.0)
        self._service_token = service_token
        self._name = name
        self._sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)

    def send(self, path: str, body: dict) -> None:
        self._sender.submit(self._send, path, body)

    def _send(self, path: str, body: dict) -> None:
        try:
            response = self._client.post(
                path, headers={"X-Atlas-Service-Token": self._service_token}, json=body
            )
            response.raise_for_status()
        except Exception:
            logger.exception("Couldn't send a %s record to core", self._name)

    def close(self) -> None:
        self._sender.shutdown(wait=True)
        self._client.close()
