"""Retrieval against Qdrant with the real embedding model, indexed the way the worker does it."""

import uuid

import pytest
from qdrant_client import QdrantClient, models

from atlas_ai.retrieval import DENSE, QdrantRetriever, QueryEmbedder

MODEL = "BAAI/bge-small-en-v1.5"
NORTHWIND, CONTOSO = uuid.uuid4(), uuid.uuid4()


@pytest.fixture(scope="module")
def embedder() -> QueryEmbedder:
    return QueryEmbedder(MODEL)


@pytest.fixture(scope="module")
def collection(qdrant_url: str, embedder: QueryEmbedder):
    client = QdrantClient(url=qdrant_url)
    name = f"test_{uuid.uuid4().hex}"
    client.create_collection(
        name,
        vectors_config={DENSE: models.VectorParams(size=384, distance=models.Distance.COSINE)},
    )
    chunks = [
        (
            NORTHWIND,
            "leave.html",
            ["Handbook", "Annual leave"],
            "Northwind staff get 25 days of leave.",
        ),
        (NORTHWIND, "hours.html", ["Handbook", "Hours"], "The office opens at 9 and closes at 6."),
        (CONTOSO, "leave.html", ["Holidays"], "Contoso staff get 30 days of annual leave a year."),
    ]
    # Passages are embedded without the query instruction, with their heading path, as indexed.
    vectors = embedder._model.encode(
        [" > ".join(path) + "\n\n" + text for _, _, path, text in chunks], normalize_embeddings=True
    )
    client.upsert(
        name,
        [
            models.PointStruct(
                id=str(uuid.uuid4()),
                vector={DENSE: [float(x) for x in vector]},
                payload={
                    "tenant_id": str(tenant),
                    "document_id": f"{tenant}-{filename}",
                    "filename": filename,
                    "acl_groups": ["everyone"],
                    "heading_path": path,
                    "pages": [1],
                    "section_id": str(uuid.uuid4()),
                    "text": text,
                },
            )
            for (tenant, filename, path, text), vector in zip(chunks, vectors, strict=True)
        ],
    )
    return client, name


def test_finds_the_tenants_best_passage_first(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(client, name, embedder, limit=5)

    passages = retriever.retrieve(NORTHWIND, "How many days of holiday do we get?")

    assert passages[0].filename == "leave.html"
    assert "25 days" in passages[0].text
    assert passages[0].heading_path == ("Handbook", "Annual leave")
    assert all("30 days" not in p.text for p in passages), "never another tenant's chunks"


def test_low_scores_are_left_out(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(client, name, embedder, limit=5, min_score=0.99)

    assert retriever.retrieve(NORTHWIND, "How many days of holiday do we get?") == []


def test_a_missing_collection_means_nothing_indexed_yet(qdrant_url: str, embedder) -> None:
    retriever = QdrantRetriever(QdrantClient(url=qdrant_url), "not_created", embedder)

    assert retriever.retrieve(NORTHWIND, "anything") == []
