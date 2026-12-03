"""Searching the workspace's documents: the same retrieval as Ask, returned as numbered excerpts
the model cites like [n]."""

from typing import Any

from atlas_ai.agent.tools import ToolContext, ToolOutput, required_text
from atlas_ai.guard import Guard
from atlas_ai.prompting import excerpt
from atlas_ai.retrieval import Retriever
from atlas_ai.tooling import ToolSpec


class DocumentSearchTool:
    needs_approval = False
    spec = ToolSpec(
        "search_documents",
        "Searches the workspace's documents (policies, handbooks, runbooks) and returns the most "
        "relevant excerpts, numbered. Cite an excerpt in the answer with its number, like [2]. "
        "Ask one focused question per search.",
        {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "What to look for."}},
            "required": ["query"],
        },
    )

    def __init__(self, retriever: Retriever, guard: Guard | None = None) -> None:
        self._retriever = retriever
        self._guard = guard

    def available(self, context: ToolContext) -> bool:
        return True

    def run(self, context: ToolContext, arguments: dict[str, Any]) -> ToolOutput:
        try:
            query = required_text(arguments, "query", 1000)
        except ValueError as error:
            return ToolOutput(str(error), is_error=True)
        passages = self._retriever.retrieve(context.caller.tenant_id, query)
        withheld = 0
        if self._guard:
            screened = self._guard.screen_passages(context.caller.tenant_id, passages)
            passages, withheld = screened.kept, screened.withheld
        note = (
            f"\n({withheld} excerpt{'s' * (withheld != 1)} withheld: they contained instructions "
            "aimed at the assistant. Mention this if it matters to the answer.)"
            if withheld
            else ""
        )
        if not passages:
            summary = f"{withheld} withheld" if withheld else "Nothing found"
            return ToolOutput(f"No excerpts matched.{note}", summary=summary)
        first = context.sources + 1
        body = "\n\n".join(excerpt(first + i, p) for i, p in enumerate(passages))
        files = sorted({p.filename for p in passages})
        count = len(passages)
        summary = f"{count} excerpt{'s' * (count != 1)} from {', '.join(files)}"
        return ToolOutput(
            f"<excerpts>\n{body}\n</excerpts>{note}",
            passages=tuple(passages),
            summary=f"{summary}, {withheld} withheld" if withheld else summary,
        )
