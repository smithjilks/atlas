"""Recording what the guards stopped, for the workspace's admins (core keeps the log)."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import httpx2 as httpx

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
    """Logs every event and sends it to core in the background: a slow or failing core never
    delays an answer, and an event that can't be sent is still in the service's log."""

    def __init__(self, core_url: str, service_token: str) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=5.0)
        self._service_token = service_token
        self._log = LogAudit()
        self._sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="guard-audit")

    def record(self, event: GuardEvent) -> None:
        self._log.record(event)
        self._sender.submit(self._send, event)

    def _send(self, event: GuardEvent) -> None:
        try:
            response = self._client.post(
                f"/internal/tenants/{event.tenant_id}/guard-events",
                headers={"X-Atlas-Service-Token": self._service_token},
                json=event.to_json(),
            )
            response.raise_for_status()
        except Exception:
            logger.exception("Couldn't send a guard event to core")

    def close(self) -> None:
        self._sender.shutdown(wait=True)
