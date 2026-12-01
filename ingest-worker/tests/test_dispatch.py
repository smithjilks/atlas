import logging

import pytest

from atlas_ingest.dispatch import EventDispatcher
from atlas_ingest.events import Envelope


def envelope(event_type: str | None) -> Envelope:
    return Envelope("t", 0, 0, "k", "id-1", event_type, "tenant", b"{}")


def test_routes_by_event_type() -> None:
    seen: list[str] = []
    dispatcher = EventDispatcher({"A": lambda e: seen.append("a"), "B": lambda e: seen.append("b")})

    dispatcher(envelope("B"))
    dispatcher(envelope("A"))

    assert seen == ["b", "a"]


@pytest.mark.parametrize("event_type", ["Unknown", None])
def test_skips_unhandled_types(event_type: str | None, caplog: pytest.LogCaptureFixture) -> None:
    dispatcher = EventDispatcher({"A": lambda e: pytest.fail("should not be called")})

    with caplog.at_level(logging.INFO):
        dispatcher(envelope(event_type))

    assert "unhandled type" in caplog.text
