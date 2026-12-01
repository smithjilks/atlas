"""Publishing events to Kafka."""

import logging
from typing import Protocol

from confluent_kafka import KafkaError, Message, Producer

logger = logging.getLogger(__name__)


class EventPublisher(Protocol):
    def publish(self, topic: str, key: str | None, value: bytes, headers: dict[str, str]) -> None:
        """Publishes one event and returns once Kafka has acknowledged it."""
        ...


class PublishError(Exception):
    """Kafka didn't acknowledge an event."""


class KafkaPublisher:
    """A synchronous publisher: each event is acknowledged by all in-sync replicas before
    ``publish`` returns, so the caller can record its work as done only once the news is out.
    The idempotent producer keeps the client's own retries from writing duplicates."""

    def __init__(self, bootstrap_servers: str, timeout_seconds: float = 30) -> None:
        self._timeout = timeout_seconds
        self._producer = Producer(
            {
                "bootstrap.servers": bootstrap_servers,
                "broker.address.family": "v4",
                "acks": "all",
                "enable.idempotence": True,
            }
        )

    def publish(self, topic: str, key: str | None, value: bytes, headers: dict[str, str]) -> None:
        errors: list[KafkaError] = []

        def delivered(error: KafkaError | None, _: Message) -> None:
            if error is not None:
                errors.append(error)

        self._producer.produce(
            topic, key=key, value=value, headers=list(headers.items()), on_delivery=delivered
        )
        if self._producer.flush(self._timeout) > 0:
            raise PublishError(f"Kafka didn't acknowledge an event on {topic} in time")
        if errors:
            raise PublishError(f"Publishing to {topic} failed: {errors[0]}")
