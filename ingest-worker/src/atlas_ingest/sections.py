"""The parent-section store: each indexed chunk's whole section, in the worker's schema."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import psycopg

from atlas_ingest.chunking import Section
from atlas_ingest.index import IndexedDocument, section_id


@dataclass(frozen=True)
class StoredSection:
    id: UUID
    document_id: UUID
    ordinal: int
    heading_path: tuple[str, ...]
    content: str
    pages: tuple[int, ...]


class SectionStore(Protocol):
    def replace(self, document: IndexedDocument, sections: Sequence[Section]) -> None: ...


class PostgresSectionStore:
    def __init__(self, conninfo: str) -> None:
        self._connection = psycopg.connect(conninfo, autocommit=True)

    def replace(self, document: IndexedDocument, sections: Sequence[Section]) -> None:
        """Stores this version's sections and drops every other version's, in one transaction."""
        rows = [
            (
                section_id(document.document_id, document.content_hash, section.index),
                document.tenant_id,
                document.document_id,
                document.content_hash,
                section.index,
                list(section.heading_path),
                section.text,
                list(section.pages),
            )
            for section in sections
        ]
        with self._connection.transaction(), self._connection.cursor() as cursor:
            cursor.execute(
                "delete from sections where document_id = %s and content_hash <> %s",
                (document.document_id, document.content_hash),
            )
            cursor.executemany(
                """
                insert into sections (id, tenant_id, document_id, content_hash, ordinal,
                                      heading_path, content, pages)
                values (%s, %s, %s, %s, %s, %s, %s, %s)
                on conflict (id) do update
                    set heading_path = excluded.heading_path,
                        content = excluded.content,
                        pages = excluded.pages
                """,
                rows,
            )

    def find(self, tenant_id: UUID, ids: Sequence[UUID]) -> list[StoredSection]:
        """The sections with these ids, in the tenant only."""
        rows = self._connection.execute(
            """
            select id, document_id, ordinal, heading_path, content, pages from sections
            where tenant_id = %s and id = any(%s) order by document_id, ordinal
            """,
            (tenant_id, list(ids)),
        ).fetchall()
        return [
            StoredSection(row[0], row[1], row[2], tuple(row[3]), row[4], tuple(row[5]))
            for row in rows
        ]

    def close(self) -> None:
        self._connection.close()
