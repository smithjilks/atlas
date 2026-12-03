"""Which model answers: the workspace's fast model for simple lookups, its main model for the rest,
and its fallback provider when the chosen one is down or rate limited."""

import logging
import re
from collections.abc import AsyncIterator, Sequence

from atlas_ai.model_access import ModelAccess
from atlas_ai.models import (
    ChatModel,
    Completion,
    Failure,
    Message,
    ModelError,
    ModelFactory,
    TextDelta,
)
from atlas_ai.tooling import Reply, ToolSpec, Transcript

logger = logging.getLogger(__name__)

# Worth trying another provider for; a bad key, unknown model or refusal would fail there too.
FALLBACK_FAILURES = frozenset({Failure.RATE_LIMITED, Failure.UNREACHABLE, Failure.FAILED})

_NEEDS_REASONING = re.compile(
    r"\b(why|how (do|does|did|should|can|could|would|is|are)|explain|compare[ds]?|comparison|"
    r"compared|differ(ence|ent|s)?|versus|vs\.?|summari[sz]e|summary|overview|pros|cons|"
    r"trade-?offs?|analy[sz]e|implications?|recommend|should (i|we)|steps|process|walk me "
    r"through|in detail|all (the|of)|list (all|every)|each|every|both|relationship|depend)\b",
    re.I,
)
MAX_SIMPLE_WORDS = 14
# A situation to apply a rule to: a statement before the question ("I work four days a week.
# How much leave do I get?") or a condition ("If deliveries were 95.5% on time, ...").
_PREMISE = re.compile(
    r"[.!]\s+\S|^\s*(if|when|suppose|assuming)\b|\b(if|unless) (i|we|my|our|a|an|the)\b", re.I
)
# Quantities to work with: amounts, durations, dates, percentages.
_QUANTITY = re.compile(
    r"\d|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|"
    r"hundred|thousand|half|twice)\b",
    re.I,
)
# Two questions in one, or one that reaches a fact through another ("the person who ...").
_CHAINED = re.compile(
    r",? and (what|who|whom|whose|how|when|where|which|can|could|is|are|do|does|must|should)\b|"
    r"\b(the|a|an) (person|people|team|teams|one|ones|someone|engineers?|staff|managers?|tool|"
    r"role|group) (who|that|which|whose|in which)\b",
    re.I,
)


class ModelRouter:
    """Sends simple lookups ("What are core hours?", "Who approves travel?") to the fast model.
    Anything that sets out a situation, works with quantities, asks two things or reaches one fact
    through another, asks for reasoning, comparison or a list, or is long, goes to the main
    model. Rules rather than a model: free, instant, and an admin can see why a question went
    where."""

    def route(self, question: str) -> str:
        words = question.split()
        if len(words) > MAX_SIMPLE_WORDS or question.count("?") > 1:
            return "main"
        for signal in (_NEEDS_REASONING, _PREMISE, _QUANTITY, _CHAINED):
            if signal.search(question):
                return "main"
        return "fast"


class RoutedModel:
    """The chosen model, falling back to the workspace's fallback provider on an outage or rate
    limit. A stream falls back only before its first piece of text, so a reader never sees two
    answers spliced together. Afterwards, `route` and `access` say who actually answered."""

    def __init__(
        self,
        route: str,
        access: ModelAccess,
        model: ChatModel,
        fallback: ModelAccess | None = None,
        factory: ModelFactory | None = None,
    ) -> None:
        self.route = route
        self.access = access
        self._model = model
        self._fallback = fallback
        self._factory = factory

    def complete(self, system: str, messages: Sequence[Message]) -> Completion:
        try:
            return self._model.complete(system, messages)
        except ModelError as error:
            return self._switch(error).complete(system, messages)

    async def stream(
        self, system: str, messages: Sequence[Message]
    ) -> AsyncIterator[TextDelta | Completion]:
        started = False
        events = self._model.stream(system, messages)
        try:
            async for event in events:
                started = started or isinstance(event, TextDelta)
                yield event
            return
        except ModelError as error:
            if started:
                raise
            model = self._switch(error)
        finally:
            await events.aclose()
        backup = model.stream(system, messages)
        try:
            async for event in backup:
                yield event
        finally:
            await backup.aclose()

    def respond(self, system: str, transcript: Transcript, tools: Sequence[ToolSpec]) -> Reply:
        try:
            return self._model.respond(system, transcript, tools)  # type: ignore[attr-defined]
        except ModelError as error:
            return self._switch(error).respond(system, transcript, tools)  # type: ignore[attr-defined]

    def _switch(self, error: ModelError) -> ChatModel:
        if self._fallback is None or self._factory is None:
            raise error
        if error.failure not in FALLBACK_FAILURES:
            raise error
        # Built only when needed: most answers never touch the fallback.
        access = self._fallback
        model = self._factory.for_workspace(access)
        logger.warning(
            "%s %s failed (%s); answering with the fallback, %s %s",
            self.access.provider.value,
            self.access.model,
            error.failure.value,
            access.provider.value,
            access.model,
        )
        self.route, self.access, self._model, self._fallback = "fallback", access, model, None
        return model


def routed_model(factory: ModelFactory, access: ModelAccess, route: str = "main") -> RoutedModel:
    """The model for a route ("fast" uses the workspace's fast model if it has one), with the
    workspace's fallback provider behind it."""
    chosen = (
        access.with_model(access.fast_model) if route == "fast" and access.fast_model else access
    )
    route = "fast" if chosen is not access else "main"
    return RoutedModel(
        route, chosen, factory.for_workspace(chosen), access.fallback_access(), factory
    )
