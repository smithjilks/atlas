"""Kafka consumer loop with at-least-once delivery."""

import logging
import threading
from collections.abc import Callable
from typing import Protocol

from confluent_kafka import Consumer, KafkaError, Message

from atlas_ingest.events import Envelope

logger = logging.getLogger(__name__)


class MessageSource(Protocol):
    """The parts of a Kafka consumer the loop uses; a fake in tests."""

    def subscribe(self, topics: list[str]) -> None: ...
    def poll(self, timeout: float) -> Message | None: ...
    def commit(self, message: Message, asynchronous: bool) -> object: ...
    def close(self) -> None: ...


def kafka_source(bootstrap_servers: str, group_id: str) -> MessageSource:
    """A consumer that commits only what the loop tells it to.

    Offsets are committed by hand after an event is handled, never automatically on a timer, so
    a crash mid-way redelivers the event instead of losing it.
    """
    return Consumer(
        {
            "bootstrap.servers": bootstrap_servers,
            "group.id": group_id,
            # Compose advertises "localhost"; skip the IPv6 attempt it would fail first.
            "broker.address.family": "v4",
            "enable.auto.commit": False,
            # A new consumer group starts from the oldest event the topic still holds.
            "auto.offset.reset": "earliest",
        }
    )


def to_envelope(message: Message) -> Envelope:
    headers = {name: value.decode() for name, value in (message.headers() or []) if value}
    key = message.key()
    return Envelope(
        topic=message.topic(),
        partition=message.partition(),
        offset=message.offset(),
        key=key.decode() if key is not None else None,
        event_id=headers.get("id"),
        event_type=headers.get("eventType"),
        tenant_id=headers.get("tenantId"),
        payload=message.value() or b"",
    )


class EventConsumer:
    """Polls a topic and hands each event to a handler, committing its offset afterwards.

    Delivery is at least once: the offset is committed only once the handler returns, so an
    event whose handling was interrupted is delivered again. If the handler raises, the loop
    stops without committing and the error propagates; the next start resumes at that event.
    """

    def __init__(
        self,
        source: MessageSource,
        topic: str,
        handler: Callable[[Envelope], None],
        poll_timeout: float = 1.0,
    ) -> None:
        self._source = source
        self._topic = topic
        self._handler = handler
        self._poll_timeout = poll_timeout
        self._stopping = threading.Event()

    def stop(self) -> None:
        """Asks the loop to finish the event in hand and return."""
        self._stopping.set()

    def run(self) -> None:
        self._source.subscribe([self._topic])
        logger.info("Consuming %s", self._topic)
        try:
            while not self._stopping.is_set():
                message = self._source.poll(self._poll_timeout)
                if message is None:
                    continue
                if message.error():
                    self._log_error(message.error())
                    continue
                self._handler(to_envelope(message))
                self._source.commit(message=message, asynchronous=False)
        finally:
            self._source.close()
            logger.info("Stopped consuming %s", self._topic)

    @staticmethod
    def _log_error(error: KafkaError) -> None:
        # Partition EOF and similar are informational; the client retries broker errors itself.
        logger.warning("Kafka: %s", error)
