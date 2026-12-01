"""The idempotency record in Postgres, as the worker's own role."""

from uuid import uuid4

import psycopg
import pytest

from atlas_ingest.config import Settings
from atlas_ingest.ledger import PostgresLedger, Processed, migrate
from tests.conftest import INGEST_PASSWORD, INGEST_USER, Database


@pytest.fixture(scope="module")
def settings(database: Database) -> Settings:
    settings = Settings(
        postgres_host=database.host,
        postgres_port=database.port,
        postgres_db=database.name,
        postgres_user=INGEST_USER,
        postgres_password=INGEST_PASSWORD,
    )
    migrate(settings.migrations_url)
    return settings


@pytest.fixture
def ledger(settings: Settings):
    ledger = PostgresLedger(settings.database_conninfo)
    yield ledger
    ledger.close()


def processed(outcome="PARSED", **changes) -> Processed:
    values = {
        "document_id": uuid4(),
        "content_hash": "ab" * 32,
        "tenant_id": uuid4(),
        "event_id": "evt-1",
        "outcome": outcome,
        "parsed_key": "parsed/key",
    } | changes
    return Processed(**values)


def test_records_what_was_processed(ledger: PostgresLedger) -> None:
    row = processed()
    assert not ledger.is_processed(row.document_id, row.content_hash)

    ledger.record(row)

    assert ledger.is_processed(row.document_id, row.content_hash)
    assert not ledger.is_processed(row.document_id, "cd" * 32)


def test_recording_twice_keeps_the_first_record(ledger: PostgresLedger) -> None:
    first = processed()
    ledger.record(first)
    ledger.record(processed("FAILED", document_id=first.document_id, failure_reason="later"))

    assert ledger._connection.execute(
        "select outcome from processed_documents where document_id = %s", (first.document_id,)
    ).fetchall() == [("PARSED",)]


def test_migrating_again_is_a_no_op(settings: Settings) -> None:
    migrate(settings.migrations_url)


def test_the_worker_role_lives_in_its_own_schema(settings: Settings, database: Database) -> None:
    with psycopg.connect(
        host=database.host,
        port=database.port,
        dbname=database.name,
        user=database.owner,
        password=database.owner_password,
        autocommit=True,
    ) as owner:
        owner.execute("create table if not exists public.core_data (id int)")
        schema = owner.execute(
            "select table_schema from information_schema.tables"
            " where table_name = 'processed_documents'"
        ).fetchone()
    assert schema == ("ingest",)
    with (
        psycopg.connect(settings.database_conninfo) as worker,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        worker.execute("select * from public.core_data")
