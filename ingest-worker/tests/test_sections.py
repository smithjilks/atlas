"""The parent-section store in Postgres, as the worker's role."""

from uuid import uuid4

import pytest

from atlas_ingest.chunking import Section
from atlas_ingest.config import Settings
from atlas_ingest.index import IndexedDocument, section_id
from atlas_ingest.sections import PostgresSectionStore
from tests.test_ledger import settings  # noqa: F401  (migrated database fixture)


@pytest.fixture
def store(settings: Settings):  # noqa: F811
    store = PostgresSectionStore(settings.database_conninfo)
    yield store
    store.close()


def sections(*texts: str) -> list[Section]:
    return [Section(i, ("Policy", f"Part {i}"), t, (i + 1,)) for i, t in enumerate(texts)]


def test_stores_sections_under_ids_the_chunks_point_to(store: PostgresSectionStore) -> None:
    doc = IndexedDocument(uuid4(), uuid4(), "a" * 64, "policy.pdf")
    store.replace(doc, sections("Leave is 25 days.", "Hours are 10 to 4."))

    ids = [section_id(doc.document_id, doc.content_hash, i) for i in range(2)]
    found = store.find(doc.tenant_id, ids)

    assert [(s.ordinal, s.content) for s in found] == [
        (0, "Leave is 25 days."),
        (1, "Hours are 10 to 4."),
    ]
    assert found[1].heading_path == ("Policy", "Part 1")
    assert found[1].pages == (2,)
    assert store.find(uuid4(), ids) == [], "another tenant can't read them"


def test_storing_a_version_again_overwrites_and_a_new_version_replaces(
    store: PostgresSectionStore,
) -> None:
    doc = IndexedDocument(uuid4(), uuid4(), "a" * 64, "policy.pdf")
    store.replace(doc, sections("one", "two"))
    store.replace(doc, sections("one", "two"))
    new = IndexedDocument(doc.tenant_id, doc.document_id, "b" * 64, "policy.pdf")

    store.replace(new, sections("three"))

    old_ids = [section_id(doc.document_id, doc.content_hash, i) for i in range(2)]
    assert store.find(doc.tenant_id, old_ids) == []
    (current,) = store.find(doc.tenant_id, [section_id(doc.document_id, "b" * 64, 0)])
    assert current.content == "three"
