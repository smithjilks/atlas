"""Which documents the worker has already processed: the idempotency record."""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol
from uuid import UUID

import psycopg
from yoyo import get_backend, read_migrations

MIGRATIONS = Path(__file__).resolve().parent / "migrations"

Outcome = Literal["PARSED", "FAILED"]


@dataclass(frozen=True)
class Processed:
    document_id: UUID
    content_hash: str
    tenant_id: UUID
    event_id: str | None
    outcome: Outcome
    parsed_key: str | None = None
    failure_reason: str | None = None


class Ledger(Protocol):
    def is_processed(self, document_id: UUID, content_hash: str) -> bool: ...
    def record(self, processed: Processed) -> None: ...


class PostgresLedger:
    """Keeps the record in the worker's own schema. One connection, autocommit: each write is
    its own statement, and an insert of a row that already exists is a no-op."""

    def __init__(self, conninfo: str) -> None:
        self._connection = psycopg.connect(conninfo, autocommit=True)

    def is_processed(self, document_id: UUID, content_hash: str) -> bool:
        row = self._connection.execute(
            "select 1 from processed_documents where document_id = %s and content_hash = %s",
            (document_id, content_hash),
        ).fetchone()
        return row is not None

    def record(self, processed: Processed) -> None:
        self._connection.execute(
            """
            insert into processed_documents
                (document_id, content_hash, tenant_id, event_id, outcome, parsed_key,
                 failure_reason)
            values (%s, %s, %s, %s, %s, %s, %s)
            on conflict (document_id, content_hash) do nothing
            """,
            (
                processed.document_id,
                processed.content_hash,
                processed.tenant_id,
                processed.event_id,
                processed.outcome,
                processed.parsed_key,
                processed.failure_reason,
            ),
        )

    def close(self) -> None:
        self._connection.close()


def migrate(url: str) -> None:
    """Applies pending migrations in ``migrations/`` (each has a ``.rollback.sql``)."""
    backend = get_backend(url)
    with backend.lock():
        backend.apply_migrations(backend.to_apply(read_migrations(str(MIGRATIONS))))
