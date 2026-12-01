"""Publishing to a real broker."""

import pytest
from confluent_kafka import Consumer

from atlas_ingest.publisher import KafkaPublisher, PublishError
from tests.test_kafka_integration import create_topic


def test_publishes_with_key_and_headers(kafka_bootstrap: str) -> None:
    topic = create_topic(kafka_bootstrap)

    KafkaPublisher(kafka_bootstrap).publish(topic, "doc-1", b'{"a": 1}', {"eventType": "X"})

    consumer = Consumer(
        {"bootstrap.servers": kafka_bootstrap, "group.id": "t", "auto.offset.reset": "earliest"}
    )
    consumer.subscribe([topic])
    try:
        message = None
        for _ in range(60):
            message = consumer.poll(0.5)
            if message is not None and not message.error():
                break
        assert message is not None
        assert (message.key(), message.value()) == (b"doc-1", b'{"a": 1}')
        assert dict(message.headers()) == {"eventType": b"X"}
    finally:
        consumer.close()


def test_fails_when_kafka_is_unreachable() -> None:
    publisher = KafkaPublisher("127.0.0.1:1", timeout_seconds=1)

    with pytest.raises(PublishError):
        publisher.publish("t", None, b"x", {})
