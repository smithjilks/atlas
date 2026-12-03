"""Tool calling, in one shape for every provider.

An agent's transcript is a list of plain dicts (so it can be checkpointed as JSON):

- ``{"role": "user", "text": ...}``
- ``{"role": "assistant", "text": ..., "tool_calls": [{"id", "name", "arguments"}]}``
- ``{"role": "tool", "results": [{"call_id", "name", "content", "is_error"}]}``

Each model adapter turns it into its provider's wire format and the reply back into a ``Reply``.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

Transcript = list[dict[str, Any]]


@dataclass(frozen=True)
class ToolSpec:
    """What the model is told about a tool: its name, what it's for, and its arguments as JSON
    Schema."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        return {"id": self.id, "name": self.name, "arguments": self.arguments}


@dataclass(frozen=True)
class Reply:
    """One turn of the model: what it wrote, and the tools it wants to call (none when done)."""

    text: str
    tool_calls: tuple[ToolCall, ...] = field(default_factory=tuple)
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0

    def to_json(self) -> dict[str, Any]:
        return {
            "role": "assistant",
            "text": self.text,
            "tool_calls": [c.to_json() for c in self.tool_calls],
        }


def user(text: str) -> dict[str, Any]:
    return {"role": "user", "text": text}


def tool_results(results: Sequence[dict[str, Any]]) -> dict[str, Any]:
    return {"role": "tool", "results": list(results)}


def tool_result(call: ToolCall, content: str, is_error: bool = False) -> dict[str, Any]:
    return {"call_id": call.id, "name": call.name, "content": content, "is_error": is_error}


class ToolCallingModel(Protocol):
    def respond(self, system: str, transcript: Transcript, tools: Sequence[ToolSpec]) -> Reply:
        """The model's next turn given the conversation so far and the tools it may call."""
        ...


def anthropic_messages(transcript: Transcript) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    for entry in transcript:
        match entry["role"]:
            case "user":
                messages.append({"role": "user", "content": entry["text"]})
            case "assistant":
                content: list[dict[str, Any]] = []
                if entry["text"]:
                    content.append({"type": "text", "text": entry["text"]})
                content += [
                    {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["arguments"]}
                    for c in entry["tool_calls"]
                ]
                messages.append({"role": "assistant", "content": content})
            case "tool":
                messages.append(
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "tool_result",
                                "tool_use_id": r["call_id"],
                                "content": r["content"],
                                "is_error": r["is_error"],
                            }
                            for r in entry["results"]
                        ],
                    }
                )
    return messages


def anthropic_tools(tools: Sequence[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools
    ]


def openai_messages(system: str, transcript: Transcript) -> list[dict[str, Any]]:
    import json

    messages: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for entry in transcript:
        match entry["role"]:
            case "user":
                messages.append({"role": "user", "content": entry["text"]})
            case "assistant":
                message: dict[str, Any] = {"role": "assistant", "content": entry["text"] or None}
                if entry["tool_calls"]:
                    message["tool_calls"] = [
                        {
                            "id": c["id"],
                            "type": "function",
                            "function": {
                                "name": c["name"],
                                "arguments": json.dumps(c["arguments"]),
                            },
                        }
                        for c in entry["tool_calls"]
                    ]
                messages.append(message)
            case "tool":
                messages += [
                    {"role": "tool", "tool_call_id": r["call_id"], "content": r["content"]}
                    for r in entry["results"]
                ]
    return messages


def openai_tools(tools: Sequence[ToolSpec]) -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
        }
        for t in tools
    ]
