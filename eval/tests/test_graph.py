"""The corpus's knowledge graph, rebuilt from the committed extractions without a model call."""

import pytest

from atlas_ai import graph as ai_graph
from atlas_eval import graph, indexing
from atlas_ingest import entities


@pytest.mark.parametrize(
    "name",
    ["The People Team", "on-call engineers", "Department heads", "your manager's approval",
     "HR portal", "Policies", "status", "Legal department", "analytics"],
)  # fmt: skip
def test_the_worker_and_the_ai_service_normalise_names_alike(name: str) -> None:
    assert entities.normalise(name) == ai_graph.normalise(name)


def test_every_chunk_of_the_corpus_has_a_saved_extraction() -> None:
    client = indexing.build()
    try:
        documents = graph.chunks_by_document(client)
    finally:
        client.close()
    cache = graph.load_cache()

    missing = [
        f"{filename} chunk {p.payload['chunk_index']}"
        for filename, points in documents.items()
        for p in points
        if graph.cache_key(graph._text(p)) not in cache
    ]

    assert missing == [], "run `make eval-graph` with ANTHROPIC_API_KEY to extract them"


def test_the_corpus_graph_bridges_a_contractor_question_to_the_procurement_limits() -> None:
    """Extraction (saved) -> the worker's resolver and store -> the AI service's graph queries,
    in a real Neo4j: the statement of work leads, through the department head who signs it, to
    the approval limits in another document."""
    from neo4j import GraphDatabase

    from atlas_ai.graph import GraphRetriever, GraphSearch
    from atlas_eval.retrieval import holds_quote

    client = indexing.build()
    try:
        with graph.loaded(client) as (url, auth), GraphDatabase.driver(url, auth=auth) as driver:
            search = GraphSearch(driver)
            question = "Up to what amount can the person who signs a contractor's statement of work approve purchases?"  # noqa: E501
            named = [e.key for e in search.named(indexing.TENANT, question)]
            passages = GraphRetriever(search, client, indexing.COLLECTION, 30).retrieve(
                indexing.TENANT, question
            )
    finally:
        client.close()

    assert "statement of work" in named
    assert any(
        p.filename == "procurement-policy.pdf"
        and holds_quote(p.text, "Up to 50,000 euros | Department head")
        for p in passages
    )
