"""Recording what each answer cost: which route answered (main model, fast model, fallback or the
cache), its tokens, estimated cost and latency. Core keeps the records for the admins' view."""

import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from atlas_ai.core_events import CoreEventSender

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Usage:
    tenant_id: UUID
    user_id: UUID | None
    feature: str  # ask | assistant
    route: str  # main | fast | fallback | cache
    provider: str | None
    model: str | None
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal | None
    latency_ms: int

    def to_json(self) -> dict:
        return {
            "userId": str(self.user_id) if self.user_id else None,
            "feature": self.feature,
            "route": self.route,
            "provider": self.provider,
            "model": self.model,
            "inputTokens": self.input_tokens,
            "outputTokens": self.output_tokens,
            "costUsd": None if self.cost_usd is None else float(self.cost_usd),
            "latencyMs": self.latency_ms,
        }


class UsageLog(Protocol):
    def record(self, usage: Usage) -> None: ...


class NoUsageLog:
    def record(self, usage: Usage) -> None:
        pass


class CoreUsageLog:
    def __init__(self, core_url: str, service_token: str) -> None:
        self._sender = CoreEventSender(core_url, service_token, "usage")

    def record(self, usage: Usage) -> None:
        self._sender.send(f"/internal/tenants/{usage.tenant_id}/usage", usage.to_json())

    def close(self) -> None:
        self._sender.close()
