"""Registering with Consul: a healthy instance is offered to the gateway, a failing one isn't."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx2 as httpx

from atlas_ai.discovery import ConsulRegistration


def health_server(status: int, fail_call: int | None = None) -> ThreadingHTTPServer:
    """Answers every check with `status`, except check number `fail_call`, which gets a 503."""
    calls = 0

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_GET(self) -> None:
            nonlocal calls
            calls += 1
            self.send_response(503 if calls == fail_call else status)
            self.end_headers()
            self.wfile.write(b'{"status": "UP"}')

    server = ThreadingHTTPServer(("0.0.0.0", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def passing(consul_url: str, service: str) -> list[str]:
    response = httpx.get(f"{consul_url}/v1/health/service/{service}", params={"passing": "true"})
    return [entry["Service"]["ID"] for entry in response.json()]


def wait_until(condition, timeout: float = 20) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("condition not met in time")
        time.sleep(0.5)


def test_only_instances_passing_their_health_check_are_offered(consul_url: str) -> None:
    healthy, failing = health_server(200), health_server(503)
    instances = [
        ConsulRegistration(
            consul_url,
            "ai-service-test",
            "host.docker.internal",
            server.server_address[1],
            check_interval="1s",
        )
        for server in (healthy, failing)
    ]
    try:
        for instance in instances:
            instance.register()

        wait_until(lambda: passing(consul_url, "ai-service-test") == [instances[0].instance_id])
    finally:
        for instance in instances:
            instance.deregister()
        healthy.shutdown()
        failing.shutdown()

    assert passing(consul_url, "ai-service-test") == []


def test_an_instance_that_misses_one_check_stays_offered(consul_url: str) -> None:
    server = health_server(200, fail_call=3)
    instance = ConsulRegistration(
        consul_url,
        "ai-service-blip",
        "host.docker.internal",
        server.server_address[1],
        check_interval="1s",
    )
    try:
        instance.register()
        wait_until(lambda: passing(consul_url, "ai-service-blip") == [instance.instance_id])
        # Checks 2 to 6 (the third fails): offered throughout.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            assert passing(consul_url, "ai-service-blip") == [instance.instance_id]
            time.sleep(0.2)
    finally:
        instance.deregister()
        server.shutdown()
