"""The knowledge graph: entities from each workspace's documents, in Neo4j.

    (:Entity {uid, tenant_id, key, name, type})-[:MENTIONED_IN]->(:Chunk {id, tenant_id, ...})
    (:Entity)-[:RELATED {type, tenant_id, document_id, chunk_id}]->(:Entity)

A Chunk node has the id of the chunk's point in Qdrant, so a graph query ends in passages the AI
service reads from the vector index. Entities are shared by every document of a tenant that
names them; that sharing is what lets a question hop from one document to another.
"""

import logging
import uuid
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from neo4j import Driver

from atlas_ingest.chunking import Chunk
from atlas_ingest.entities import EntityResolver, Resolution, normalise
from atlas_ingest.extraction import EntityExtractor, Extraction, LlmEntityExtractor
from atlas_ingest.index import IndexedDocument, chunk_id
from atlas_ingest.models import ModelUnusableError, TenantModels, TextModelFactory

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GraphChunk:
    id: uuid.UUID
    extraction: Extraction


class GraphStore(Protocol):
    def replace(
        self, document: IndexedDocument, chunks: Sequence[GraphChunk], resolution: Resolution
    ) -> None: ...


_SCHEMA = (
    "CREATE CONSTRAINT entity_uid IF NOT EXISTS FOR (e:Entity) REQUIRE e.uid IS UNIQUE",
    "CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE",
    "CREATE INDEX entity_tenant_key IF NOT EXISTS FOR (e:Entity) ON (e.tenant_id, e.key)",
    "CREATE INDEX entity_tenant_type IF NOT EXISTS FOR (e:Entity) ON (e.tenant_id, e.type)",
    "CREATE INDEX chunk_document IF NOT EXISTS FOR (c:Chunk) ON (c.tenant_id, c.document_id)",
)

_FORGET_DOCUMENT = """
MATCH (c:Chunk {tenant_id: $tenant, document_id: $document})
DETACH DELETE c
WITH count(*) AS ignored
MATCH (:Entity {tenant_id: $tenant})-[r:RELATED {document_id: $document}]->()
DELETE r
"""

_WRITE_CHUNKS = """
UNWIND $chunks AS chunk
MERGE (c:Chunk {id: chunk.id})
SET c.tenant_id = $tenant, c.document_id = $document, c.filename = $filename
WITH c, chunk
UNWIND chunk.entities AS entity
MERGE (e:Entity {uid: $tenant + ':' + entity.key})
  ON CREATE SET e.tenant_id = $tenant, e.key = entity.key, e.name = entity.name,
                e.type = entity.type, e.embedding = $vectors[entity.key]
MERGE (e)-[:MENTIONED_IN]->(c)
"""

_WRITE_RELATIONS = """
UNWIND $relations AS relation
MATCH (a:Entity {uid: $tenant + ':' + relation.source})
MATCH (b:Entity {uid: $tenant + ':' + relation.target})
CREATE (a)-[:RELATED {type: relation.type, tenant_id: $tenant, document_id: $document,
                      chunk_id: relation.chunk}]->(b)
"""

_EXISTING = """
MATCH (e:Entity {tenant_id: $tenant}) WHERE e.key IN $keys RETURN e.key AS key
"""

_CLOSEST = """
MATCH (e:Entity {tenant_id: $tenant, type: $type})
WHERE e.embedding IS NOT NULL
WITH e, vector.similarity.cosine(e.embedding, $vector) AS similarity
WHERE similarity >= $min
RETURN e.key AS key ORDER BY similarity DESC LIMIT 1
"""

# Entities no chunk mentions any more, after a document changed.
_PRUNE = """
MATCH (e:Entity {tenant_id: $tenant})
WHERE NOT (e)-[:MENTIONED_IN]->()
DETACH DELETE e
"""


class Neo4jGraphStore:
    """Replacing a document's part of the graph is one transaction, so a question never sees a
    document half written; doing it again for the same version gives the same graph."""

    def __init__(self, driver: Driver, database: str | None = None) -> None:
        self._driver = driver
        self._database = database

    def ensure_schema(self) -> None:
        for statement in _SCHEMA:
            self._driver.execute_query(statement, database_=self._database)

    def existing(self, tenant_id: uuid.UUID, keys) -> set[str]:
        records, _, _ = self._driver.execute_query(
            _EXISTING, tenant=str(tenant_id), keys=list(keys), database_=self._database
        )
        return {r["key"] for r in records}

    def closest(self, tenant_id: uuid.UUID, type: str, vector, min_similarity: float):
        records, _, _ = self._driver.execute_query(
            _CLOSEST,
            tenant=str(tenant_id),
            type=type,
            vector=[float(x) for x in vector],
            min=min_similarity,
            database_=self._database,
        )
        return records[0]["key"] if records else None

    def replace(
        self, document: IndexedDocument, chunks: Sequence[GraphChunk], resolution: Resolution
    ) -> None:
        keys = resolution.keys
        params = {
            "tenant": str(document.tenant_id),
            "document": str(document.document_id),
            "filename": document.filename,
            "chunks": [
                {
                    "id": str(chunk.id),
                    "entities": [
                        {"key": keys[e.name], "name": e.name, "type": e.type}
                        for e in chunk.extraction.entities
                    ],
                }
                for chunk in chunks
            ],
            "vectors": {k: [float(x) for x in v] for k, v in resolution.vectors.items()},
            "relations": [
                {
                    "source": keys[r.source],
                    "type": r.type,
                    "target": keys[r.target],
                    "chunk": str(chunk.id),
                }
                for chunk in chunks
                for r in chunk.extraction.relations
                if keys[r.source] != keys[r.target]
            ],
        }
        with self._driver.session(database=self._database) as session:
            session.execute_write(_replace, params)


def _replace(tx, params: dict) -> None:
    tx.run(_FORGET_DOCUMENT, params).consume()
    tx.run(_WRITE_CHUNKS, params).consume()
    tx.run(_WRITE_RELATIONS, params).consume()
    tx.run(_PRUNE, params).consume()


class GraphIndexing:
    """Extracts a document's entities with the workspace's own model and writes them to the
    graph. A workspace without a model, or with one that refuses, gets no graph for the
    document; the document is still searchable. Anything else (rate limits, the provider or
    Neo4j unreachable) propagates, so the event is retried."""

    def __init__(
        self,
        models: TenantModels,
        factory: TextModelFactory,
        store: GraphStore,
        resolver: EntityResolver | None = None,
        concurrency: int = 4,
    ) -> None:
        self._models = models
        self._factory = factory
        self._store = store
        self._resolver = resolver
        self._concurrency = concurrency

    def index(self, document: IndexedDocument, chunks: Sequence[Chunk]) -> int:
        """Indexes the document's entities and returns how many chunks named any."""
        access = self._models.for_tenant(document.tenant_id)
        if access is None:
            logger.info("Tenant %s has no model; no graph for %s", document.tenant_id, document)
            return 0
        try:
            extractor = LlmEntityExtractor(self._factory.for_access(access))
            extracted = self.extract(extractor, document, chunks)
        except ModelUnusableError as error:
            logger.warning("No graph for document %s: %s", document.document_id, error)
            return 0
        return self.write(document, extracted)

    def extract(
        self, extractor: EntityExtractor, document: IndexedDocument, chunks: Sequence[Chunk]
    ) -> list[GraphChunk]:
        texts = [c.embedding_text for c in chunks]
        with ThreadPoolExecutor(self._concurrency) as pool:
            extractions = list(pool.map(extractor.extract, texts))
        return [
            GraphChunk(chunk_id(document.document_id, document.content_hash, c.index), e)
            for c, e in zip(chunks, extractions, strict=True)
        ]

    def write(self, document: IndexedDocument, chunks: Sequence[GraphChunk]) -> int:
        entities = [(e.name, e.type) for c in chunks for e in c.extraction.entities]
        if self._resolver is not None:
            resolution = self._resolver.resolve(document.tenant_id, entities)
        else:
            resolution = Resolution({n: normalise(n) or n.lower() for n, _ in entities}, {})
        self._store.replace(document, chunks, resolution)
        named = sum(1 for c in chunks if c.extraction.entities)
        logger.info(
            "Graph for document %s: %d of %d chunks name entities",
            document.document_id,
            named,
            len(chunks),
        )
        return named
