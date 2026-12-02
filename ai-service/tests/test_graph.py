"""Graph retrieval against a real Neo4j, holding a graph shaped the way the ingestion worker
writes it: (:Entity)-[:MENTIONED_IN]->(:Chunk) and (:Entity)-[:RELATED {chunk_id}]->(:Entity)."""

import uuid

import pytest
from neo4j import GraphDatabase
from qdrant_client import QdrantClient, models

from atlas_ai.graph import GraphRetriever, GraphSearch, candidate_names, normalise
from tests.conftest import NEO4J_PASSWORD

NORTHWIND, CONTOSO = uuid.uuid4(), uuid.uuid4()
# Chunk ids, as in Qdrant.
SOW, LIMITS, HOTELS, LEAVE, OTHER = (str(uuid.uuid4()) for _ in range(5))

# (tenant, chunk, [(source key, relation, target key)])
FACTS = [
    (NORTHWIND, SOW, [("department head", "SIGNS", "statement of work")]),
    (NORTHWIND, LIMITS, [("department head", "APPROVES", "up to 50 000 euro")]),
    (NORTHWIND, HOTELS, [("department head", "APPROVES", "hotel stay over the limit")]),
    (NORTHWIND, LEAVE, [("manager", "APPROVES", "annual leave")]),
    (CONTOSO, OTHER, [("department head", "SIGNS", "statement of work")]),
]


@pytest.fixture(scope="module")
def driver(neo4j_url):
    driver = GraphDatabase.driver(neo4j_url, auth=("neo4j", NEO4J_PASSWORD))
    for tenant, chunk, relations in FACTS:
        for source, kind, target in relations:
            driver.execute_query(
                """MERGE (c:Chunk {id: $chunk}) SET c.tenant_id = $t
                   MERGE (a:Entity {uid: $t + ':' + $a}) SET a.tenant_id = $t, a.key = $a,
                         a.name = $a
                   MERGE (b:Entity {uid: $t + ':' + $b}) SET b.tenant_id = $t, b.key = $b,
                         b.name = $b
                   MERGE (a)-[:MENTIONED_IN]->(c) MERGE (b)-[:MENTIONED_IN]->(c)
                   CREATE (a)-[:RELATED {type: $kind, tenant_id: $t, chunk_id: $chunk}]->(b)""",
                t=str(tenant),
                chunk=chunk,
                a=source,
                b=target,
                kind=kind,
            )
    yield driver
    driver.close()


def test_names_are_normalised_like_the_worker() -> None:
    assert normalise("The People Team") == "people"
    assert normalise("on-call engineers") == "on call engineer"
    assert "statement of work" in candidate_names("Who signs a contractor's statement of work?")
    assert "who" not in candidate_names("Who signs it?")


def test_finds_the_entities_a_question_names_most_specific_first(driver) -> None:
    search = GraphSearch(driver)

    named = search.named(NORTHWIND, "What can the department head sign? (head of the department)")

    assert [e.key for e in named] == ["department head"]


def test_hubs_are_not_followed(driver) -> None:
    search = GraphSearch(driver, max_mentions=2)

    assert search.named(NORTHWIND, "What does the department head approve?") == []


def test_one_hop_past_a_named_entity_reaches_the_other_document(driver) -> None:
    search = GraphSearch(driver)

    chunks = search.chunks(NORTHWIND, ["statement of work"], limit=10)

    assert chunks[0] == SOW, "the fact about the entity itself comes first"
    assert set(chunks[1:]) == {LIMITS, HOTELS}, "then what its neighbour is related to"
    assert OTHER not in chunks


def test_a_path_between_two_named_entities_ranks_first(driver) -> None:
    search = GraphSearch(driver)

    chunks = search.chunks(NORTHWIND, ["statement of work", "up to 50 000 euro"], limit=10)

    assert set(chunks[:2]) == {SOW, LIMITS}


def test_another_tenants_graph_is_never_reached(driver) -> None:
    search = GraphSearch(driver)

    assert search.named(uuid.uuid4(), "Who signs a statement of work?") == []
    assert OTHER not in search.chunks(NORTHWIND, ["department head"], limit=10)
    assert search.chunks(CONTOSO, ["statement of work"], limit=10) == [OTHER]


def test_passages_are_read_from_qdrant_and_checked_against_the_tenant(qdrant_url, driver):
    client = QdrantClient(url=qdrant_url)
    name = f"test_{uuid.uuid4().hex}"
    client.create_collection(name, vectors_config={})
    points = [
        (SOW, NORTHWIND, "contractor-guide.html", "A department head signs the statement of work."),
        (LIMITS, NORTHWIND, "procurement.pdf", "Up to 50,000 euros: department head."),
        (HOTELS, CONTOSO, "travel.pdf", "Moved to another tenant by mistake."),
    ]
    client.upsert(
        name,
        [
            models.PointStruct(
                id=chunk,
                vector={},
                payload={
                    "tenant_id": str(tenant),
                    "acl_groups": ["everyone"],
                    "document_id": filename,
                    "filename": filename,
                    "heading_path": [],
                    "text": text,
                },
            )
            for chunk, tenant, filename, text in points
        ],
    )
    retriever = GraphRetriever(GraphSearch(driver), client, name)

    passages = retriever.retrieve(NORTHWIND, "Who signs a contractor's statement of work?")

    assert [p.filename for p in passages] == ["contractor-guide.html", "procurement.pdf"]
