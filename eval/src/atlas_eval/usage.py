"""Counting tokens per model, so every report says what a run cost."""

import threading
from collections import defaultdict
from dataclasses import dataclass

import anthropic

from atlas_ai.pricing import KNOWN_PRICES

# US dollars per million tokens (input, output): the AI service's table, so the eval and the
# admins' usage view agree. Unknown models are counted but not priced.
PRICES: dict[str, tuple[float, float]] = KNOWN_PRICES


@dataclass
class ModelUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class UsageMeter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.by_model: dict[str, ModelUsage] = defaultdict(ModelUsage)

    def add(self, model: str, input_tokens: int | None, output_tokens: int | None) -> None:
        with self._lock:
            usage = self.by_model[model]
            usage.calls += 1
            usage.input_tokens += input_tokens or 0
            usage.output_tokens += output_tokens or 0

    def cost(self) -> float | None:
        total = 0.0
        for model, usage in self.by_model.items():
            # The longest matching name: "claude-opus-5" must not price "claude-opus-5-5".
            names = [name for name in PRICES if model.startswith(name)]
            price = PRICES[max(names, key=len)] if names else None
            if price is None:
                return None
            total += (usage.input_tokens * price[0] + usage.output_tokens * price[1]) / 1e6
        return total

    def summary(self) -> dict:
        return {
            "models": {m: vars(u) for m, u in sorted(self.by_model.items())},
            "costUsd": None if (cost := self.cost()) is None else round(cost, 4),
        }

    def meter_anthropic(self, client):
        """Wraps an (async or sync) Anthropic client's messages.create to record usage. Callers such
        as RAGAS pick sync or async by the wrapper's own type, so it must match the client's."""
        create = client.messages.create
        meter = self

        if isinstance(client, anthropic.AsyncAnthropic):

            async def metered(*args, **kwargs):
                response = await create(*args, **kwargs)
                meter._record(response)
                return response

        else:

            def metered(*args, **kwargs):
                response = create(*args, **kwargs)
                meter._record(response)
                return response

        client.messages.create = metered
        return client

    def _record(self, response) -> None:
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.add(response.model, usage.input_tokens, usage.output_tokens)
