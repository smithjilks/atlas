"""Recording what the guards stopped, for the workspace's admins (core keeps the log)."""

import logging
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from atlas_ai.core_events import CoreEventSender

logger = logging.getLogger(__name__)

SAMPLE_LENGTH = 300


@dataclass(frozen=True)
class GuardEvent:
    tenant_id: UUID
    user_id: UUID | None  # None for what no member typed (a withheld excerpt)
    stage: str  # question | excerpt | web | answer
    action: str  # blocked | withheld
    layer: str  # rules | classifier | policy
    reason: str
    # The text that was stopped, shortened and with personal data masked.
    sample: str

    def to_json(self) -> dict:
        return {
            "userId": str(self.user_id) if self.user_id else None,
            "stage": self.stage,
            "action": self.action,
            "layer": self.layer,
            "reason": self.reason,
            "sample": self.sample[:SAMPLE_LENGTH],
        }


class GuardAudit(Protocol):
    def record(self, event: GuardEvent) -> None: ...


class LogAudit:
    def record(self, event: GuardEvent) -> None:
        logger.warning(
            "Guard %s a %s for tenant %s (%s: %s)",
            event.action,
            event.stage,
            event.tenant_id,
            event.layer,
            event.reason,
        )


class CoreGuardAudit:
    """Logs every event and sends it to core in the background, for the admins' log."""

    def __init__(self, core_url: str, service_token: str) -> None:
        self._sender = CoreEventSender(core_url, service_token, "guard-audit")
        self._log = LogAudit()

    def record(self, event: GuardEvent) -> None:
        self._log.record(event)
        self._sender.send(f"/internal/tenants/{event.tenant_id}/guard-events", event.to_json())

    def close(self) -> None:
        self._sender.close()
