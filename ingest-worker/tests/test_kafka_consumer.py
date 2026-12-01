import pytest

from atlas_ingest.events import Envelope
from atlas_ingest.kafka_consumer import EventConsumer, to_envelope
from tests.fakes import FakeMessage, FakeSource


def run(messages: list[FakeMessage], handler) -> FakeSource:
    source = FakeSource(messages)
    consumer = EventConsumer(source, "atlas.document.events", handler, poll_timeout=0)
    source.on_empty = consumer.stop
    consumer.run()
    return source


def test_reads_headers_key_and_payload() -> None:
    message = FakeMessage(
        value_=b'{"a": 1}',
        key_=b"doc-1",
        headers_=[("id", b"evt-1"), ("eventType", b"DocumentUploaded"), ("tenantId", b"t-1")],
        partition_=2,
        offset_=7,
    )

    envelope = to_envelope(message)

    assert envelope == Envelope(
        "atlas.document.events", 2, 7, "doc-1", "evt-1", "DocumentUploaded", "t-1", b'{"a": 1}'
    )


def test_commits_each_event_after_handling_it() -> None:
    handled: list[int] = []

    source = run(
        [FakeMessage(offset_=0), FakeMessage(offset_=1)], lambda e: handled.append(e.offset)
    )

    assert source.subscribed == ["atlas.document.events"]
    assert handled == [0, 1]
    assert source.committed == [0, 1]
    assert source.closed


def test_a_failing_handler_stops_the_loop_without_committing() -> None:
    def handler(envelope: Envelope) -> None:
        if envelope.offset == 1:
            raise RuntimeError("boom")

    source = FakeSource([FakeMessage(offset_=0), FakeMessage(offset_=1), FakeMessage(offset_=2)])
    consumer = EventConsumer(source, "atlas.document.events", handler, poll_timeout=0)

    with pytest.raises(RuntimeError, match="boom"):
        consumer.run()

    # Offset 1 isn't committed, so the next start redelivers it.
    assert source.committed == [0]
    assert source.closed


def test_skips_error_messages() -> None:
    handled: list[int] = []

    source = run(
        [FakeMessage(offset_=0, error_="broker hiccup"), FakeMessage(offset_=1)],
        lambda e: handled.append(e.offset),
    )

    assert handled == [1]
    assert source.committed == [1]
