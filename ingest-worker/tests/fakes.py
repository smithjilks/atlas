"""Hand-written stand-ins for Kafka client objects."""

from dataclasses import dataclass, field


@dataclass
class FakeMessage:
    """Duck-types confluent_kafka.Message."""

    value_: bytes = b"{}"
    key_: bytes | None = b"key"
    headers_: list[tuple[str, bytes]] = field(default_factory=list)
    topic_: str = "atlas.document.events"
    partition_: int = 0
    offset_: int = 0
    error_: object = None

    def value(self) -> bytes:
        return self.value_

    def key(self) -> bytes | None:
        return self.key_

    def headers(self) -> list[tuple[str, bytes]]:
        return self.headers_

    def topic(self) -> str:
        return self.topic_

    def partition(self) -> int:
        return self.partition_

    def offset(self) -> int:
        return self.offset_

    def error(self) -> object:
        return self.error_


@dataclass
class FakeSource:
    """Duck-types confluent_kafka.Consumer: serves queued messages, then stops the consumer."""

    messages: list[FakeMessage]
    on_empty: object = None
    subscribed: list[str] = field(default_factory=list)
    committed: list[int] = field(default_factory=list)
    closed: bool = False

    def subscribe(self, topics: list[str]) -> None:
        self.subscribed = topics

    def poll(self, timeout: float) -> FakeMessage | None:
        if self.messages:
            return self.messages.pop(0)
        if callable(self.on_empty):
            self.on_empty()
        return None

    def commit(self, message: FakeMessage, asynchronous: bool) -> None:
        assert not asynchronous
        self.committed.append(message.offset())

    def close(self) -> None:
        self.closed = True
