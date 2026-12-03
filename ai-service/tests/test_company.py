"""The assistant's sample company data, behind row-level security, and the read-only role."""

from datetime import date
from uuid import uuid4

import psycopg
import pytest

from atlas_ai.agent import company
from atlas_ai.agent.store import in_workspace


def test_loading_the_sample_replaces_a_workspaces_data_and_no_one_elses(agent_db) -> None:
    acme, globex = uuid4(), uuid4()

    counts = company.load(agent_db.owner, acme, date(2026, 12, 3))
    company.load(agent_db.owner, acme, date(2026, 12, 3))  # again: replaced, not doubled
    company.load(agent_db.owner, globex, date(2026, 12, 3))

    assert counts == {"people": 12, "leave_balances": 12, "expenses": 16, "incidents": 8}
    with in_workspace(agent_db.reader, acme) as db:
        assert db.execute("SELECT count(*) FROM company.people").fetchone()[0] == 12
        tenants = db.execute("SELECT DISTINCT tenant_id FROM company.expenses").fetchall()
        assert tenants == [(acme,)]
    assert company.has_data(agent_db.owner, globex)
    assert not company.has_data(agent_db.owner, uuid4())


def test_the_reader_sees_nothing_without_a_workspace(agent_db) -> None:
    company.load(agent_db.owner, uuid4())

    with psycopg.connect(agent_db.reader) as db:
        assert db.execute("SELECT count(*) FROM company.people").fetchone()[0] == 0


def test_the_reader_cannot_write_or_see_the_agents_own_tables(agent_db) -> None:
    tenant = uuid4()
    company.load(agent_db.owner, tenant)

    with (
        pytest.raises(psycopg.errors.ReadOnlySqlTransaction),
        in_workspace(agent_db.reader, tenant) as db,
    ):
        db.execute("DELETE FROM company.people")
    with (
        pytest.raises(psycopg.errors.InsufficientPrivilege),
        in_workspace(agent_db.reader, tenant) as db,
    ):
        db.execute("SELECT * FROM agent.tickets")


def test_the_sample_meets_the_policies_it_is_meant_to_test(agent_db) -> None:
    tenant = uuid4()
    company.load(agent_db.owner, tenant, date(2026, 12, 3))

    with in_workspace(agent_db.reader, tenant) as db:
        over_carry_over = db.execute(
            "SELECT count(*) FROM company.leave_balances "
            "WHERE entitlement_days + carried_over_days - taken_days > 5"
        ).fetchone()[0]
        no_receipt = db.execute(
            "SELECT count(*) FROM company.expenses WHERE amount_eur > 25 AND NOT has_receipt"
        ).fetchone()[0]
        missing_reviews = db.execute(
            "SELECT count(*) FROM company.incidents WHERE severity = 'SEV1' "
            "AND review_completed_on IS NULL AND opened_at < now() - interval '5 days'"
        ).fetchone()[0]
    assert over_carry_over > 0
    assert no_receipt > 0
    assert missing_reviews > 0
