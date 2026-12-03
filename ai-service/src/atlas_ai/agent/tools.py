"""What the assistant can do: each tool has a spec the model reads, runs for one member's
workspace, and says whether a member must approve it first (anything that changes something
outside Atlas)."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol
from uuid import UUID

from atlas_ai.auth import Caller
from atlas_ai.retrieval import Passage
from atlas_ai.tooling import ToolSpec


@dataclass(frozen=True)
class ToolContext:
    caller: Caller
    run_id: UUID
    # Passages already cited in this run; a document search numbers its excerpts after them.
    sources: int = 0
    # The workspace's own web search key, if it set one.
    search_key: str | None = None


@dataclass(frozen=True)
class ToolOutput:
    """What the model reads back. An error is something it can correct (a bad column name) or
    tell the member about; it never ends the run."""

    content: str
    is_error: bool = False
    passages: tuple[Passage, ...] = field(default_factory=tuple)
    # A short line for the member's view of the run ("12 rows", "Created OPS-7").
    summary: str = ""


class Tool(Protocol):
    spec: ToolSpec
    needs_approval: bool

    def available(self, context: ToolContext) -> bool: ...

    def run(self, context: ToolContext, arguments: dict[str, Any]) -> ToolOutput: ...


class Toolbox:
    def __init__(self, tools: Sequence[Tool]) -> None:
        self._tools = {t.spec.name: t for t in tools}

    def offered(self, context: ToolContext) -> list[Tool]:
        return [t for t in self._tools.values() if t.available(context)]

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)


def required_text(arguments: dict[str, Any], name: str, limit: int) -> str:
    """A required string argument, or a ValueError the model can act on."""
    value = arguments.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{name}' is required and must be text")
    if len(value) > limit:
        raise ValueError(f"'{name}' is longer than {limit} characters")
    return value.strip()
