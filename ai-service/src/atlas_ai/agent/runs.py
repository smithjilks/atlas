"""Starting and resuming the assistant's runs for members, as a stream of events for the page."""

import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command

from atlas_ai.agent import graph as agent_graph
from atlas_ai.agent.graph import AgentState, Limits
from atlas_ai.agent.tools import Toolbox, ToolContext
from atlas_ai.auth import Caller
from atlas_ai.citations import Citation, cite
from atlas_ai.guard import Guard
from atlas_ai.guard.grounding import Grounding
from atlas_ai.model_access import ModelSettings
from atlas_ai.model_routing import routed_model
from atlas_ai.models import ModelFactory
from atlas_ai.pricing import Prices
from atlas_ai.usage import NoUsageLog, Usage, UsageLog

logger = logging.getLogger(__name__)


class RunNotFoundError(Exception):
    """No such run for this member (it may be someone else's)."""


class RunNotWaitingError(Exception):
    """The run isn't waiting for an approval."""


@dataclass(frozen=True)
class Started:
    run_id: str


@dataclass(frozen=True)
class Activity:
    """A tool call ran (or was declined, or failed)."""

    entry: dict[str, Any]


@dataclass(frozen=True)
class ApprovalNeeded:
    """The run is paused until the member approves or declines this call."""

    entry: dict[str, Any]


@dataclass(frozen=True)
class Answered:
    text: str
    citations: list[Citation] = field(default_factory=list)
    stopped: str | None = None
    steps: int = 0
    tokens: int = 0
    grounding: Grounding | None = None


Event = Started | Activity | ApprovalNeeded | Answered


@dataclass(frozen=True)
class RunView:
    """A run as the page shows it after a reload."""

    run_id: str
    question: str
    activity: list[dict[str, Any]]
    waiting: dict[str, Any] | None
    answer: Answered | None


class AgentRuns:
    def __init__(
        self,
        settings: ModelSettings,
        factory: ModelFactory,
        toolbox: Toolbox,
        checkpointer: BaseCheckpointSaver,
        limits: Limits | None = None,
        guard: Guard | None = None,
        usage: UsageLog | None = None,
        prices: Prices | None = None,
    ) -> None:
        self._settings = settings
        self._factory = factory
        self._toolbox = toolbox
        self._checkpointer = checkpointer
        self._limits = limits or Limits()
        self._guard = guard
        self._usage = usage or NoUsageLog()
        self._prices = prices or Prices()

    def start(self, caller: Caller, question: str) -> Iterator[Event]:
        """Raises GuardBlockedError, before the run starts, for a question the guard refuses."""
        question = question.strip()
        for_model = self._guard.check_question(caller, question) if self._guard else question
        run_id = uuid4()
        yield Started(str(run_id))
        yield from self._drive(
            caller, run_id, agent_graph.initial_state(run_id, caller, question, for_model)
        )

    def resume(self, caller: Caller, run_id: UUID, approved: bool) -> Iterator[Event]:
        """Carries on a paused run with the member's decision on the waiting call."""
        snapshot = self._snapshot(caller, run_id)
        if not snapshot.interrupts:
            raise RunNotWaitingError("This run isn't waiting for an approval")
        yield from self._drive(caller, run_id, Command(resume={"approved": approved}))

    def view(self, caller: Caller, run_id: UUID) -> RunView:
        snapshot = self._snapshot(caller, run_id)
        state: AgentState = snapshot.values
        waiting = snapshot.interrupts[0].value if snapshot.interrupts else None
        answer = self._answered(state) if "answer" in state and not waiting else None
        return RunView(
            state["run_id"], state["question"], list(state.get("activity", [])), waiting, answer
        )

    def _drive(self, caller: Caller, run_id: UUID, start: Any) -> Iterator[Event]:
        access = self._settings.for_caller(caller.token)
        # The main model (the assistant needs its tool use), with the fallback provider behind it.
        model = routed_model(self._factory, access)

        def context_for(state: AgentState) -> ToolContext:
            return ToolContext(caller, run_id, len(state.get("sources", [])), access.search_api_key)

        compiled = agent_graph.build(
            model,
            self._toolbox,
            context_for,
            self._checkpointer,
            self._limits,
            instructions=access.instructions,
        )
        config = {"configurable": {"thread_id": str(run_id)}}
        started = time.perf_counter()
        for update in compiled.stream(start, config, stream_mode="updates"):
            for node, changes in update.items():
                if node == "act" and changes:
                    for entry in changes.get("activity", []):
                        yield Activity(entry)
        snapshot = compiled.get_state(config)
        if snapshot.interrupts:
            yield ApprovalNeeded(snapshot.interrupts[0].value)
            return
        state: AgentState = snapshot.values
        if self._guard and not state.get("reviewed"):
            state = self._review(compiled, config, caller, state)
        answered = self._answered(state)
        logger.info(
            "Assistant run %s for tenant %s: %d steps, %d tokens, %d tool calls, %.0f ms%s",
            run_id,
            caller.tenant_id,
            answered.steps,
            answered.tokens,
            len(state.get("activity", [])),
            (time.perf_counter() - started) * 1000,
            f", stopped at {answered.stopped}" if answered.stopped else "",
        )
        tokens_in, tokens_out = state.get("input_tokens", 0), state.get("output_tokens", 0)
        answering = model.access
        self._usage.record(
            Usage(
                caller.tenant_id,
                caller.user_id,
                "assistant",
                model.route,
                answering.provider.value,
                answering.model,
                tokens_in,
                tokens_out,
                self._prices.cost(answering.provider, answering.model, tokens_in, tokens_out),
                int((time.perf_counter() - started) * 1000),
            )
        )
        yield answered

    def _review(self, compiled, config, caller: Caller, state: AgentState) -> AgentState:
        """Runs the output guard once on the final answer and keeps the result with the run."""
        reviewed = self._guard.review_answer(
            caller, state.get("answer", ""), agent_graph.passages(state)
        )
        compiled.update_state(
            config,
            {
                "answer": reviewed.text,
                "reviewed": True,
                "leaked": reviewed.leaked,
                "grounding": reviewed.grounding.to_json() if reviewed.grounding else None,
            },
        )
        return compiled.get_state(config).values

    def _snapshot(self, caller: Caller, run_id: UUID):
        compiled = agent_graph.build(None, self._toolbox, None, self._checkpointer, self._limits)
        snapshot = compiled.get_state({"configurable": {"thread_id": str(run_id)}})
        state = snapshot.values or {}
        if state.get("tenant_id") != str(caller.tenant_id) or state.get("user_id") != str(
            caller.user_id
        ):
            raise RunNotFoundError("No such run")
        return snapshot

    @staticmethod
    def _answered(state: AgentState) -> Answered:
        cited = cite(state.get("answer", ""), agent_graph.passages(state))
        grounding = state.get("grounding")
        return Answered(
            cited.text,
            [] if state.get("leaked") else cited.citations,
            state.get("stopped"),
            state.get("steps", 0),
            state.get("tokens", 0),
            Grounding.from_json(grounding) if grounding else None,
        )
