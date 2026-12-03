"""Retrieval against Qdrant with the real embedding model, indexed the way the worker does it."""

import uuid

import pytest
from fastembed import SparseTextEmbedding
from qdrant_client import QdrantClient, models

from atlas_ai.retrieval import (
    DENSE,
    SPARSE,
    FixedIndex,
    LiveIndex,
    QdrantRetriever,
    QueryEmbedder,
    SparseQueryEncoder,
)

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
        sparse_vectors_config={SPARSE: models.SparseVectorParams(modifier=models.Modifier.IDF)},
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
        (NORTHWIND, "expenses.html", ["Expenses"], "Expense claims are paid with the next salary."),
        (NORTHWIND, "forms.html", ["Forms"], "Mileage goes on form TX-4471, signed by a manager."),
        (NORTHWIND, "hotels.html", ["Forms"], "Hotels go on form TX-4417, signed by a manager."),
    ]
    # Passages are embedded without the query instruction, with their heading path, as indexed.
    texts = [" > ".join(path) + "\n\n" + text for _, _, path, text in chunks]
    vectors = embedder._model.encode(texts, normalize_embeddings=True)
    bm25 = list(SparseTextEmbedding("Qdrant/bm25").embed(texts))
    client.upsert(
        name,
        [
            models.PointStruct(
                id=str(uuid.uuid4()),
                vector={
                    DENSE: [float(x) for x in vector],
                    SPARSE: models.SparseVector(
                        indices=terms.indices.tolist(), values=terms.values.tolist()
                    ),
                },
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
            for (tenant, filename, path, text), vector, terms in zip(
                chunks, vectors, bm25, strict=True
            )
        ],
    )
    return client, name


def test_finds_the_tenants_best_passage_first(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(client, FixedIndex(name, embedder), limit=5)

    passages = retriever.retrieve(NORTHWIND, "How many days of holiday do we get?")

    assert passages[0].filename == "leave.html"
    assert "25 days" in passages[0].text
    assert passages[0].heading_path == ("Handbook", "Annual leave")
    assert all("30 days" not in p.text for p in passages), "never another tenant's chunks"


def test_low_scores_are_left_out(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(client, FixedIndex(name, embedder), limit=5, min_score=0.99)

    assert retriever.retrieve(NORTHWIND, "How many days of holiday do we get?") == []


def test_a_missing_collection_means_nothing_indexed_yet(qdrant_url: str, embedder) -> None:
    retriever = QdrantRetriever(QdrantClient(url=qdrant_url), FixedIndex("not_created", embedder))

    assert retriever.retrieve(NORTHWIND, "anything") == []


def test_hybrid_search_finds_an_exact_code(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(
        client, FixedIndex(name, embedder), limit=3, sparse=SparseQueryEncoder()
    )

    passages = retriever.retrieve(NORTHWIND, "TX-4471")

    assert passages[0].filename == "forms.html"
    assert all(p.filename != "leave.html" or "30 days" not in p.text for p in passages)


def test_hybrid_search_keeps_to_the_tenant(collection, embedder) -> None:
    client, name = collection
    retriever = QdrantRetriever(
        client, FixedIndex(name, embedder), limit=10, sparse=SparseQueryEncoder()
    )

    passages = retriever.retrieve(NORTHWIND, "How many days of annual leave a year?")

    assert passages[0].filename == "leave.html"
    assert all("30 days" not in p.text for p in passages)


class NamedEmbedder:
    def __init__(self, model: str) -> None:
        self.model = model

    def embed(self, question: str) -> list[float]:
        return [1.0, 0.0]


def _version(client: QdrantClient, name: str, model: str | None) -> None:
    client.create_collection(
        name,
        vectors_config={DENSE: models.VectorParams(size=2, distance=models.Distance.COSINE)},
        metadata={"embedding_model": model} if model else None,
    )


def _point(client: QdrantClient, alias: str, collection: str) -> None:
    operations = [
        models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=alias))
        for a in client.get_aliases().aliases
        if a.alias_name == alias
    ]
    operations.append(
        models.CreateAliasOperation(
            create_alias=models.CreateAlias(collection_name=collection, alias_name=alias)
        )
    )
    client.update_collection_aliases(change_aliases_operations=operations)


def test_the_live_index_pairs_each_version_with_its_own_model(qdrant_url: str) -> None:
    client = QdrantClient(url=qdrant_url)
    alias = f"live_{uuid.uuid4().hex[:8]}"
    _version(client, f"{alias}_v1", "base")
    _version(client, f"{alias}_v2", "/models/tuned")
    _point(client, alias, f"{alias}_v1")
    now = [0.0]
    base = NamedEmbedder("base")
    index = LiveIndex(
        client, alias, base, "base", NamedEmbedder, refresh_seconds=5, clock=lambda: now[0]
    )

    assert index.resolve() == (f"{alias}_v1", base)

    _point(client, alias, f"{alias}_v2")
    now[0] = 4.0
    # Within the refresh time the old pairing holds: still consistent, just not yet switched.
    assert index.resolve() == (f"{alias}_v1", base)
    now[0] = 5.0
    collection, embedder = index.resolve()
    assert collection == f"{alias}_v2"
    assert embedder.model == "/models/tuned"


def test_without_versions_the_alias_name_is_searched_with_the_configured_model(
    qdrant_url: str,
) -> None:
    client = QdrantClient(url=qdrant_url)
    base = NamedEmbedder("base")
    index = LiveIndex(client, f"legacy_{uuid.uuid4().hex[:8]}", base, "base", NamedEmbedder)
    name, embedder = index.resolve()
    assert name.startswith("legacy_")
    assert embedder is base
