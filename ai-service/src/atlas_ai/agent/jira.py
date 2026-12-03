"""A stand-in for Jira: tickets are kept in the assistant's own schema. Creating one changes
something outside the conversation, so the run pauses for the member to approve it first."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg

from atlas_ai.agent.tools import ToolContext, ToolOutput, required_text
from atlas_ai.tooling import ToolSpec

PRIORITIES = ("Low", "Medium", "High")


@dataclass(frozen=True)
class Ticket:
    key: str
    summary: str
    description: str
    priority: str
    created_by: UUID
    created_at: datetime


class MockJira:
    def __init__(self, conninfo: str) -> None:
        self._conninfo = conninfo

    def create(
        self, tenant_id: UUID, by: UUID, run_id: UUID, summary: str, description: str, priority: str
    ) -> Ticket:
        with psycopg.connect(self._conninfo) as db:
            row = db.execute(
                "INSERT INTO agent.tickets (tenant_id, summary, description, priority, created_by,"
                " run_id) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id, created_at",
                (tenant_id, summary, description, priority, by, run_id),
            ).fetchone()
        return Ticket(f"OPS-{row[0]}", summary, description, priority, by, row[1])

    def list(self, tenant_id: UUID, limit: int = 50) -> list[Ticket]:
        with psycopg.connect(self._conninfo) as db:
            rows = db.execute(
                "SELECT id, summary, description, priority, created_by, created_at"
                " FROM agent.tickets WHERE tenant_id = %s ORDER BY created_at DESC LIMIT %s",
                (tenant_id, limit),
            ).fetchall()
        return [Ticket(f"OPS-{r[0]}", *r[1:]) for r in rows]


class CreateTicketTool:
    needs_approval = True
    spec = ToolSpec(
        "create_jira_ticket",
        "Creates a ticket in the team's Jira. The member is shown the ticket and must approve it "
        "before it is created; if they decline, say so and don't try again.",
        {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "A one-line title."},
                "description": {"type": "string", "description": "What needs doing, and why."},
                "priority": {"type": "string", "enum": list(PRIORITIES)},
            },
            "required": ["summary", "description", "priority"],
        },
    )

    def __init__(self, jira: MockJira) -> None:
        self._jira = jira

    def available(self, context: ToolContext) -> bool:
        return True

    def run(self, context: ToolContext, arguments: dict[str, Any]) -> ToolOutput:
        try:
            summary = required_text(arguments, "summary", 200)
            description = required_text(arguments, "description", 4000)
        except ValueError as error:
            return ToolOutput(str(error), is_error=True)
        priority = arguments.get("priority")
        if priority not in PRIORITIES:
            return ToolOutput(f"'priority' must be one of {', '.join(PRIORITIES)}", is_error=True)
        ticket = self._jira.create(
            context.caller.tenant_id,
            context.caller.user_id,
            context.run_id,
            summary,
            description,
            priority,
        )
        return ToolOutput(
            f"Created {ticket.key}: {ticket.summary} ({ticket.priority})",
            summary=f"Created {ticket.key}",
        )
