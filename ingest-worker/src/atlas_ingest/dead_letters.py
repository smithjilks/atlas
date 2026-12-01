"""The dead-letter topic: events the worker gave up on, kept for inspection and replay."""

from datetime import UTC, datetime

from atlas_ingest.events import Envelope
from atlas_ingest.publisher import EventPublisher

MAX_REASON_LENGTH = 1000


class DeadLetters:
    """Copies an event the worker can never handle to the dead-letter topic, unchanged, with
    headers saying where it came from and why it failed. Replaying one is a matter of producing
    its value and original headers back to ``dlq.topic`` once the cause is fixed."""

    def __init__(self, publisher: EventPublisher, topic: str) -> None:
        self._publisher = publisher
        self._topic = topic

    def send(self, envelope: Envelope, error: Exception) -> None:
        original = {
            "id": envelope.event_id,
            "eventType": envelope.event_type,
            "tenantId": envelope.tenant_id,
        }
        headers = {name: value for name, value in original.items() if value is not None}
        headers |= {
            "dlq.topic": envelope.topic,
            "dlq.partition": str(envelope.partition),
            "dlq.offset": str(envelope.offset),
            "dlq.error": type(error).__name__,
            "dlq.reason": str(error)[:MAX_REASON_LENGTH],
            "dlq.at": datetime.now(UTC).isoformat(),
        }
        self._publisher.publish(self._topic, envelope.key, envelope.payload, headers)
