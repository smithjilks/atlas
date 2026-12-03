"""The assistant's Postgres schemas: migrations, and connections scoped to one workspace."""

import contextlib
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote
from uuid import UUID

import psycopg
from yoyo import get_backend, read_migrations

MIGRATIONS = Path(__file__).parent / "migrations"


def migrate(host: str, port: int, db: str, user: str, password: str) -> None:
    """Applies pending migrations (as the owner role, whose search_path is the agent schema, so
    yoyo's own tables live there too)."""
    url = f"postgresql+psycopg://{quote(user)}:{quote(password)}@{host}:{port}/{db}"
    backend = get_backend(url)
    with backend.lock():
        backend.apply_migrations(backend.to_apply(read_migrations(str(MIGRATIONS))))


@contextlib.contextmanager
def in_workspace(conninfo: str, tenant_id: UUID) -> Iterator[psycopg.Connection]:
    """A transaction in which row-level security admits only this workspace's rows."""
    with psycopg.connect(conninfo) as connection, connection.transaction():
        connection.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
        yield connection
