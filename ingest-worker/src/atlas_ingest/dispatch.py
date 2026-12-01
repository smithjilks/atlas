"""Routes consumed events to the handler for their type."""

import logging
from collections.abc import Callable, Mapping

from atlas_ingest.events import Envelope

logger = logging.getLogger(__name__)

Handler = Callable[[Envelope], None]


class EventDispatcher:
    """Calls the handler registered for an envelope's ``eventType`` header.

    Events of other types are logged and skipped rather than failing, so a producer can start
    publishing a new type before every consumer knows it.
    """

    def __init__(self, handlers: Mapping[str, Handler]) -> None:
        self._handlers = dict(handlers)

    def __call__(self, envelope: Envelope) -> None:
        handler = self._handlers.get(envelope.event_type or "")
        if handler is None:
            logger.info(
                "Skipping event %s of unhandled type %r", envelope.event_id, envelope.event_type
            )
            return
        handler(envelope)
