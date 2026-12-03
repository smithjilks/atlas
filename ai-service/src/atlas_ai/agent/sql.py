"""Read-only SQL over the workspace's company data.

Defence in depth, so no single check has to be perfect:
1. sqlglot parses the query: one SELECT, reading only the allow-listed company tables, with no
   functions that reach outside the query (sleeping, settings, files, other databases).
2. It runs as a role that has SELECT on the company schema and nothing else, in a read-only
   transaction with a statement timeout.
3. Row-level security admits only the asking member's workspace, set for each query.
"""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
import sqlglot
from sqlglot import exp

from atlas_ai.agent import company
from atlas_ai.agent.store import in_workspace
from atlas_ai.agent.tools import ToolContext, ToolOutput, required_text
from atlas_ai.tooling import ToolSpec

TABLES = frozenset({"people", "leave_balances", "expenses", "incidents"})
# Functions that act outside the query or read server state; anything starting pg_ too.
_BLOCKED_FUNCTIONS = frozenset(
    {"set_config", "current_setting", "dblink", "lo_import", "lo_export", "query_to_xml"}
)
_WRITES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter)


class UnsafeQueryError(ValueError):
    """The query isn't one the tool runs; the message tells the model why."""


def checked(sql: str) -> str:
    """The query, if it only reads allow-listed tables; raises UnsafeQueryError otherwise."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="postgres") if s is not None]
    except sqlglot.errors.ParseError as error:
        detail = re.sub(r"\x1b\[[0-9;]*m", "", str(error))  # sqlglot underlines with colour codes
        raise UnsafeQueryError(f"The SQL couldn't be parsed: {detail}") from error
    if len(statements) != 1:
        raise UnsafeQueryError("Send exactly one SELECT statement")
    query = statements[0]
    if not isinstance(query, exp.Query):
        raise UnsafeQueryError("Only SELECT queries can run")
    if any(query.find_all(*_WRITES)):
        raise UnsafeQueryError("Only SELECT queries can run")
    if any(query.find_all(exp.Lock)):
        raise UnsafeQueryError("Queries can't lock rows")
    ctes = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        name, schema = table.name.lower(), table.db.lower()
        if not schema and name in ctes:
            continue
        if table.catalog or schema not in ("", "company") or name not in TABLES:
            allowed = ", ".join(f"company.{t}" for t in sorted(TABLES))
            raise UnsafeQueryError(f"Only these tables can be queried: {allowed}")
    for function in query.find_all(exp.Func):
        name = function.sql_name() if not isinstance(function, exp.Anonymous) else function.name
        name = name.lower()
        if name.startswith("pg_") or name in _BLOCKED_FUNCTIONS:
            raise UnsafeQueryError(f"The function {name} isn't allowed")
    return query.sql(dialect="postgres")


class SqlTool:
    needs_approval = False

    def __init__(self, reader_conninfo: str, max_rows: int = 50) -> None:
        self._conninfo = reader_conninfo
        self._max_rows = max_rows
        self.spec = ToolSpec(
            "query_company_data",
            "Runs one read-only PostgreSQL SELECT over the company's own records and returns the "
            "rows. Use it for facts about people, leave, expenses and incidents; use "
            "search_documents for policies and rules. Tables (all in schema company):\n"
            f"{company.SCHEMA}\n"
            f"At most {max_rows} rows come back; aggregate or filter rather than listing "
            "everything.",
            {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "One PostgreSQL SELECT statement."}
                },
                "required": ["sql"],
            },
        )

    def available(self, context: ToolContext) -> bool:
        return True

    def run(self, context: ToolContext, arguments: dict[str, Any]) -> ToolOutput:
        try:
            sql = checked(required_text(arguments, "sql", 4000))
        except ValueError as error:
            return ToolOutput(str(error), is_error=True, summary="Query refused")
        limited = f"SELECT * FROM ({sql}) AS result LIMIT {self._max_rows + 1}"
        try:
            with in_workspace(self._conninfo, context.caller.tenant_id) as db:
                cursor = db.execute(limited)
                columns = [c.name for c in cursor.description or ()]
                rows = cursor.fetchall()
        except psycopg.Error as error:
            message = (error.diag.message_primary if error.diag else None) or str(error)
            return ToolOutput(
                f"The database said: {message}", is_error=True, summary="Query failed"
            )
        truncated = len(rows) > self._max_rows
        rows = rows[: self._max_rows]
        lines = ["columns: " + " | ".join(columns)]
        lines += [" | ".join(_cell(v) for v in row) for row in rows]
        if truncated:
            lines.append(f"(only the first {self._max_rows} rows; filter or aggregate for more)")
        if not rows:
            lines.append("(no rows)")
        return ToolOutput("\n".join(lines), summary=f"{len(rows)} row{'s' * (len(rows) != 1)}")


def _cell(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, datetime):
        return value.isoformat(timespec="minutes")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)
