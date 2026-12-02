"""The graph in a real Neo4j: what a document writes, and what replacing it leaves behind."""

import uuid
from typing import ClassVar

import pytest
from neo4j import GraphDatabase

from atlas_ingest.chunking import Chunk
from atlas_ingest.entities import EntityResolver
from atlas_ingest.extraction import Entity, Extraction, Relation
from atlas_ingest.graph import GraphChunk, GraphIndexing, Neo4jGraphStore
from atlas_ingest.index import IndexedDocument, chunk_id
from atlas_ingest.models import ModelAccess, ModelUnusableError, Provider
from tests.conftest import NEO4J_PASSWORD

SIGNS = Extraction(
    (Entity("department head", "ROLE"), Entity("statement of work", "DOCUMENT")),
    (Relation("department head", "SIGNS", "statement of work"),),
)
APPROVES = Extraction(
    (Entity("Department head", "ROLE"), Entity("purchase", "TOPIC")),
    (Relation("Department head", "APPROVES", "purchase"),),
)


@pytest.fixture(scope="module")
def driver(neo4j_url):
    driver = GraphDatabase.driver(neo4j_url, auth=("neo4j", NEO4J_PASSWORD))
    Neo4jGraphStore(driver).ensure_schema()
    yield driver
    driver.close()


def document(tenant: uuid.UUID, filename: str = "contractor-guide.pdf") -> IndexedDocument:
    return IndexedDocument(tenant, uuid.uuid4(), "a" * 64, filename)


def write(driver, doc: IndexedDocument, *extractions: Extraction, resolver=None):
    indexing = GraphIndexing(None, None, Neo4jGraphStore(driver), resolver)
    chunks = [GraphChunk(uuid.uuid4(), e) for e in extractions]
    indexing.write(doc, chunks)
    return chunks


def query(driver, cypher: str, **params) -> list[dict]:
    records, _, _ = driver.execute_query(cypher, params)
    return [r.data() for r in records]


def test_two_documents_naming_an_entity_share_it(driver) -> None:
    tenant = uuid.uuid4()
    write(driver, document(tenant), SIGNS)
    write(driver, document(tenant, "procurement-policy.pdf"), APPROVES)

    rows = query(
        driver,
        """MATCH (:Entity {tenant_id: $t, key: 'statement of work'})<-[:RELATED]-(h:Entity)
                 -[r:RELATED]->(p:Entity)
           RETURN h.name AS head, r.type AS relation, p.name AS target""",
        t=str(tenant),
    )

    assert rows == [{"head": "department head", "relation": "APPROVES", "target": "purchase"}]


def test_writing_a_document_again_replaces_its_part(driver) -> None:
    tenant = uuid.uuid4()
    doc = document(tenant)
    write(driver, doc, SIGNS)
    write(driver, doc, SIGNS)
    write(driver, doc, APPROVES)

    entities = query(
        driver, "MATCH (e:Entity {tenant_id: $t}) RETURN e.key AS key ORDER BY key", t=str(tenant)
    )
    relations = query(
        driver,
        "MATCH (:Entity {tenant_id: $t})-[r:RELATED]->() RETURN r.type AS type",
        t=str(tenant),
    )

    assert [e["key"] for e in entities] == ["department head", "purchase"]
    assert relations == [{"type": "APPROVES"}]


def test_tenants_never_share_entities(driver) -> None:
    northwind, contoso = uuid.uuid4(), uuid.uuid4()
    write(driver, document(northwind), SIGNS)
    write(driver, document(contoso), SIGNS)

    rows = query(
        driver,
        """MATCH (e:Entity {key: 'department head'})-[:MENTIONED_IN]->(c:Chunk)
           WHERE e.tenant_id IN [$a, $b]
           RETURN e.tenant_id AS tenant, c.tenant_id AS chunk_tenant""",
        a=str(northwind),
        b=str(contoso),
    )

    assert len(rows) == 2
    assert all(r["tenant"] == r["chunk_tenant"] for r in rows)


class Models:
    def __init__(self, access):
        self.access = access

    def for_tenant(self, tenant_id):
        return self.access


class Factory:
    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def for_access(self, access):
        if self.error:
            raise self.error
        reply = self.reply

        class Model:
            def complete(self, system, prompt):
                return reply

        return Model()


def chunk(index: int, text: str) -> Chunk:
    return Chunk(index, 0, "text", text, ("Engagement",), (1,), 10)


def test_indexing_extracts_with_the_tenants_model_and_keys_chunks_like_the_vector_index(
    driver,
) -> None:
    tenant = uuid.uuid4()
    doc = document(tenant)
    reply = """{"entities": [{"name": "department head", "type": "ROLE"},
                             {"name": "statement of work", "type": "DOCUMENT"}],
                "relations": [{"source": "department head", "relation": "SIGNS",
                               "target": "statement of work"}]}"""
    access = ModelAccess(Provider.ANTHROPIC, "claude-haiku-5-5", None, "key")
    indexing = GraphIndexing(Models(access), Factory(reply), Neo4jGraphStore(driver))

    named = indexing.index(doc, [chunk(0, "A department head signs the statement of work.")])

    assert named == 1
    rows = query(
        driver,
        "MATCH (:Entity {tenant_id: $t})-[:MENTIONED_IN]->(c:Chunk) RETURN DISTINCT c.id AS id",
        t=str(tenant),
    )
    assert rows == [{"id": str(chunk_id(doc.document_id, doc.content_hash, 0))}]


def test_no_model_or_a_refused_one_means_no_graph() -> None:
    doc = document(uuid.uuid4())
    access = ModelAccess(Provider.ANTHROPIC, "claude-haiku-5-5", None, "bad")

    class Store:
        def replace(self, *args):
            raise AssertionError("nothing to write")

    assert GraphIndexing(Models(None), Factory(), Store()).index(doc, [chunk(0, "x")]) == 0
    refused = GraphIndexing(Models(access), Factory(error=ModelUnusableError("bad key")), Store())
    assert refused.index(doc, [chunk(0, "x")]) == 0


class Embedder:
    VECTORS: ClassVar[dict[str, list[float]]] = {
        "HR portal": [1.0, 0.0],
        "human resources portal": [0.96, 0.28],
        "expenses tool": [0.0, 1.0],
    }

    def embed_documents(self, texts):
        return [self.VECTORS[t] for t in texts]


def test_a_paraphrase_in_a_later_document_joins_the_entity_by_embedding(driver) -> None:
    tenant = uuid.uuid4()
    store = Neo4jGraphStore(driver)
    resolver = EntityResolver(Embedder(), store)
    portal = Extraction((Entity("HR portal", "SYSTEM"), Entity("expenses tool", "SYSTEM")))
    paraphrase = Extraction((Entity("human resources portal", "SYSTEM"),))

    write(driver, document(tenant), portal, resolver=resolver)
    write(driver, document(tenant, "handbook.pdf"), paraphrase, resolver=resolver)

    rows = query(
        driver,
        """MATCH (e:Entity {tenant_id: $t})-[:MENTIONED_IN]->(c:Chunk)
           RETURN e.key AS key, count(c) AS chunks ORDER BY key""",
        t=str(tenant),
    )
    assert rows == [{"key": "expenses tool", "chunks": 1}, {"key": "hr portal", "chunks": 2}]
