"""Estimating what an answer cost from its token counts, to show admins and compare routes.

Prices are US dollars per million tokens (input, output). Only models with a published price are
listed; others record no cost rather than a guess. Operators add or override prices with
ATLAS_AI_MODEL_PRICES, e.g. {"gpt-5": [1.25, 10]}. Models on a workspace's own Ollama server cost
nothing per token.
"""

import json
from decimal import Decimal

from atlas_ai.model_access import Provider

# Anthropic list prices (standard tier; Haiku 5.5 at its rate for prompts up to 100K tokens).
KNOWN_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}

_MILLION = Decimal(1_000_000)


class Prices:
    def __init__(self, extra: dict[str, tuple[float, float]] | None = None) -> None:
        self._prices = {**KNOWN_PRICES, **(extra or {})}

    @classmethod
    def from_setting(cls, setting: str) -> "Prices":
        if not setting.strip():
            return cls()
        parsed = json.loads(setting)
        return cls({model: (float(p[0]), float(p[1])) for model, p in parsed.items()})

    def cost(
        self, provider: Provider, model: str, input_tokens: int, output_tokens: int
    ) -> Decimal | None:
        """The estimated cost in dollars, or None when the model's price isn't known."""
        if provider is Provider.OLLAMA:
            return Decimal(0)
        price = self._prices.get(model)
        if price is None:
            return None
        cost = (
            Decimal(str(price[0])) * input_tokens + Decimal(str(price[1])) * output_tokens
        ) / _MILLION
        return cost.quantize(Decimal("0.000001"))
