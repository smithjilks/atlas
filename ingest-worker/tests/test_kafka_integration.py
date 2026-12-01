"""The consumer loop against a real broker: delivery, headers and committed offsets."""

import threading
import uuid

from confluent_kafka import Producer
from confluent_kafka.admin import AdminClient, NewTopic

from atlas_ingest.events import Envelope
from atlas_ingest.kafka_consumer import EventConsumer, kafka_source


def create_topic(bootstrap: str) -> str:
    topic = f"test.{uuid.uuid4().hex}"
    # Keep the client referenced until the future resolves; a collected client cancels it.
    admin = AdminClient({"bootstrap.servers": bootstrap})
    futures = admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)])
    futures[topic].result(timeout=30)
    return topic


def produce(bootstrap: str, topic: str, key: str, event_type: str, value: bytes) -> None:
    producer = Producer({"bootstrap.servers": bootstrap})
    producer.produce(
        topic, key=key, value=value, headers=[("id", key.encode()), ("eventType", event_type)]
    )
    producer.flush(30)


def consume(bootstrap: str, group: str, topic: str, expected: int) -> list[Envelope]:
    """Runs the consumer until it has handled ``expected`` events, or for at most 30 seconds."""
    received: list[Envelope] = []
    done = threading.Event()

    def handler(envelope: Envelope) -> None:
        received.append(envelope)
        if len(received) >= expected:
            done.set()

    consumer = EventConsumer(kafka_source(bootstrap, group), topic, handler, poll_timeout=0.2)
    thread = threading.Thread(target=consumer.run)
    thread.start()
    done.wait(timeout=30 if expected else 5)
    consumer.stop()
    thread.join(timeout=30)
    return received


def test_events_are_delivered_once_per_group_after_commit(kafka_bootstrap: str) -> None:
    topic = create_topic(kafka_bootstrap)
    produce(kafka_bootstrap, topic, "doc-1", "DocumentUploaded", b'{"n": 1}')
    produce(kafka_bootstrap, topic, "doc-2", "DocumentUploaded", b'{"n": 2}')

    first = consume(kafka_bootstrap, "group-a", topic, expected=2)

    assert [e.key for e in first] == ["doc-1", "doc-2"]
    assert first[0].event_type == "DocumentUploaded"
    assert first[0].event_id == "doc-1"
    assert first[1].payload == b'{"n": 2}'
    # Committed: the same group starts after them; another group reads them again.
    assert consume(kafka_bootstrap, "group-a", topic, expected=0) == []
    assert len(consume(kafka_bootstrap, "group-b", topic, expected=2)) == 2
