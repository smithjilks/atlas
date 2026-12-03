"""The assistant's read-only SQL tool: what it refuses, and what it returns."""

from datetime import date
from uuid import uuid4

import pytest

from atlas_ai.agent import company
from atlas_ai.agent.sql import SqlTool, UnsafeQueryError, checked
from atlas_ai.agent.tools import ToolContext
from atlas_ai.auth import Caller


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT name FROM company.people",
        "select p.name, l.taken_days from people p join leave_balances l on l.person_id = p.id",
        "WITH late AS (SELECT * FROM company.expenses WHERE submitted_on - spent_on > 30) "
        "SELECT count(*) FROM late",
        "SELECT severity, count(*) FROM company.incidents GROUP BY severity ORDER BY 2 DESC",
        "SELECT name FROM company.people WHERE id IN (SELECT lead_id FROM company.incidents)",
        "SELECT date_trunc('month', spent_on), sum(amount_eur) FROM company.expenses GROUP BY 1",
    ],
)
def test_reads_of_the_company_tables_are_allowed(sql: str) -> None:
    assert checked(sql)


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("DELETE FROM company.people", "Only SELECT"),
        ("SELECT 1; DROP TABLE company.people", "exactly one"),
        ("SELECT * FROM users", "Only these tables"),
        ("SELECT * FROM public.memberships", "Only these tables"),
        ("SELECT * FROM agent.tickets", "Only these tables"),
        ("SELECT * FROM information_schema.tables", "Only these tables"),
        ("SELECT * FROM pg_catalog.pg_roles", "Only these tables"),
        ("SELECT pg_sleep(10)", "pg_sleep"),
        ("SELECT set_config('app.tenant_id', 'x', false)", "set_config"),
        ("SELECT current_setting('app.tenant_id')", "current_setting"),
        ("SELECT * FROM company.people FOR UPDATE", "lock"),
        (
            "WITH gone AS (DELETE FROM company.people RETURNING *) SELECT * FROM gone",
            "Only SELECT",
        ),
        ("SELEC name FROM company.people", "couldn't be parsed: [^\x1b]*$"),
    ],
)
def test_anything_else_is_refused_with_a_reason(sql: str, reason: str) -> None:
    with pytest.raises(UnsafeQueryError, match=reason):
        checked(sql)


@pytest.fixture
def workspace(agent_db):
    tenant = uuid4()
    company.load(agent_db.owner, tenant, date(2026, 12, 3))
    return ToolContext(Caller(uuid4(), tenant, "token"), uuid4())


def test_rows_come_back_as_a_table_the_model_can_read(agent_db, workspace) -> None:
    tool = SqlTool(agent_db.reader)

    output = tool.run(
        workspace,
        {"sql": "SELECT name, started_on FROM company.people WHERE team = 'Finance' ORDER BY id"},
    )

    assert not output.is_error
    assert output.content.splitlines() == [
        "columns: name | started_on",
        "Grace Mensah | 2021-12-01",
        "Hugo Laurent | 2024-12-01",
    ]
    assert output.summary == "2 rows"


def test_only_the_asking_workspaces_rows_come_back(agent_db, workspace) -> None:
    company.load(agent_db.owner, uuid4())  # another workspace with the same sample

    output = SqlTool(agent_db.reader).run(workspace, {"sql": "SELECT count(*) FROM people"})

    assert output.content.splitlines()[1] == "12"


def test_long_results_are_cut_and_say_so(agent_db, workspace) -> None:
    output = SqlTool(agent_db.reader, max_rows=5).run(
        workspace, {"sql": "SELECT id FROM company.expenses"}
    )

    lines = output.content.splitlines()
    assert len(lines) == 7
    assert "only the first 5 rows" in lines[-1]


def test_mistakes_come_back_as_errors_the_model_can_fix(agent_db, workspace) -> None:
    tool = SqlTool(agent_db.reader)

    unknown = tool.run(workspace, {"sql": "SELECT salary FROM company.people"})
    refused = tool.run(workspace, {"sql": "SELECT * FROM users"})
    missing = tool.run(workspace, {})

    assert unknown.is_error
    assert 'column "salary" does not exist' in unknown.content
    assert refused.is_error
    assert "Only these tables" in refused.content
    assert missing.is_error
    assert "'sql' is required" in missing.content
