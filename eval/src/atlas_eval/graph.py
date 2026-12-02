"""The evaluation corpus's knowledge graph, built with the worker's own code.

Extraction costs a model call per chunk, so each chunk's extraction is saved in
graph/extractions.jsonl, keyed by a hash of the chunk's text, the model and the prompt, and that
file is committed: the graph is rebuilt from it for free, by anyone, including CI. Only chunks
with nothing saved for them are sent to the model again (with ANTHROPIC_API_KEY set).

Docling's layout output differs a little between machines (model weights, CPU), so the same PDF
can split into slightly different chunks. A chunk with no exact match borrows the saved
extractions of the same document whose text it overlaps (see ``saved_extraction``).

Neo4j comes from ATLAS_EVAL_NEO4J_URL when set (compose's, say), or else a throwaway container.
"""

import contextlib
import hashlib
import json
import logging
import os
import re
import uuid
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

import anthropic
from neo4j import Driver, GraphDatabase
from qdrant_client import QdrantClient, models

from atlas_eval import indexing
from atlas_eval.usage import UsageMeter
from atlas_ingest.chunking import Chunk
from atlas_ingest.embeddings import SentenceTransformerEmbedder
from atlas_ingest.entities import EntityResolver
from atlas_ingest.extraction import SYSTEM_PROMPT, LlmEntityExtractor, from_json
from atlas_ingest.graph import GraphChunk, GraphIndexing, Neo4jGraphStore
from atlas_ingest.index import IndexedDocument
from atlas_ingest.models import AnthropicTextModel

logger = logging.getLogger(__name__)

EXTRACTIONS = Path(__file__).resolve().parents[2] / "graph" / "extractions.jsonl"
MODEL = "claude-haiku-5-5"
NEO4J_IMAGE = "neo4j:5.26-community"
_PASSWORD = "atlas-eval-password"


class MissingExtractionsError(RuntimeError):
    """Chunks have no saved extraction and there is no API key to make them."""


def cache_key(text: str, model: str = MODEL) -> str:
    return hashlib.sha256(f"{model}\0{SYSTEM_PROMPT}\0{text}".encode()).hexdigest()[:24]


def load_cache(path: Path = EXTRACTIONS) -> dict[str, dict]:
    if not path.exists():
        return {}
    rows = (json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return {row["key"]: row for row in rows}


# A saved chunk stands in for another when this share of the smaller one's words is in both.
OVERLAP = 0.5


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.lower()))


def saved_extraction(cache: dict[str, dict], filename: str, text: str) -> dict | None:
    """The saved extraction for this chunk: its own, or else the union of those saved for the
    overlapping chunks of the same document (another machine chunked it a little differently).
    None when nothing saved overlaps it."""
    row = cache.get(cache_key(text))
    if row is not None:
        return row
    words = _words(text)
    overlapping = [
        r
        for r in cache.values()
        if r["filename"] == filename
        and words
        and (saved := _words(r.get("text", "")))
        and len(words & saved) / min(len(words), len(saved)) >= OVERLAP
    ]
    if not overlapping:
        return None
    entities = {(e["name"], e["type"]): e for r in overlapping for e in r["entities"]}
    relations = {json.dumps(x, sort_keys=True): x for r in overlapping for x in r["relations"]}
    return {"entities": list(entities.values()), "relations": list(relations.values())}


def save_cache(rows: dict[str, dict], path: Path = EXTRACTIONS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows.values(), key=lambda r: (r["filename"], r["chunk"]))
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in ordered))


def chunks_by_document(client: QdrantClient) -> dict[str, list]:
    points, offset = [], None
    while True:
        batch, offset = client.scroll(
            indexing.COLLECTION,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="tenant_id", match=models.MatchValue(value=str(indexing.TENANT))
                    )
                ]
            ),
            limit=256,
            offset=offset,
            with_payload=True,
        )
        points.extend(batch)
        if offset is None:
            break
    documents: dict[str, list] = defaultdict(list)
    for point in points:
        documents[point.payload["filename"]].append(point)
    for found in documents.values():
        found.sort(key=lambda p: p.payload["chunk_index"])
    return dict(documents)


def _as_chunk(point) -> Chunk:
    payload = point.payload
    return Chunk(
        payload["chunk_index"], 0, "text", payload["text"], tuple(payload["heading_path"]), (), 0
    )


def _text(point) -> str:
    """What the worker sends the model: the chunk with its heading path."""
    return _as_chunk(point).embedding_text


def extract(client: QdrantClient, meter: UsageMeter | None = None, concurrency: int = 4) -> int:
    """Extracts every chunk not in the saved file; returns how many were sent to the model."""
    cache = load_cache()
    documents = chunks_by_document(client)
    missing = [
        (filename, point)
        for filename, points in documents.items()
        for point in points
        if saved_extraction(cache, filename, _text(point)) is None
    ]
    if not missing:
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise MissingExtractionsError(
            f"{len(missing)} chunks have no saved extraction; set ANTHROPIC_API_KEY to make them"
        )
    api = anthropic.Anthropic(max_retries=4)
    if meter is not None:
        meter.meter_anthropic(api)
    extractor = LlmEntityExtractor(AnthropicTextModel(api, MODEL, 2048))
    indexing_ = GraphIndexing(None, None, None, concurrency=concurrency)
    for filename in sorted({f for f, _ in missing}):
        points = [p for f, p in missing if f == filename]
        chunks = [_as_chunk(p) for p in points]
        document = IndexedDocument(indexing.TENANT, indexing.document_id(filename), "", filename)
        extracted = indexing_.extract(extractor, document, chunks)
        for point, chunk in zip(points, extracted, strict=True):
            key = cache_key(_text(point))
            cache[key] = {
                "key": key,
                "filename": filename,
                "chunk": point.payload["chunk_index"],
                "model": MODEL,
                "text": _text(point),
                **chunk.extraction.to_json(),
            }
        save_cache(cache)
        logger.info("Extracted %d chunks of %s", len(points), filename)
    return len(missing)


def load(client: QdrantClient, driver: Driver) -> int:
    """Writes the corpus's graph from the saved extractions; returns how many entities it has."""
    cache = load_cache()
    store = Neo4jGraphStore(driver)
    store.ensure_schema()
    driver.execute_query("MATCH (n) WHERE n.tenant_id = $t DETACH DELETE n", t=str(indexing.TENANT))
    graph = GraphIndexing(None, None, store, EntityResolver(SentenceTransformerEmbedder(), store))
    for filename, points in sorted(chunks_by_document(client).items()):
        document = IndexedDocument(indexing.TENANT, indexing.document_id(filename), "", filename)
        chunks = []
        for point in points:
            row = saved_extraction(cache, filename, _text(point))
            if row is None:
                raise MissingExtractionsError(f"No saved extraction for a chunk of {filename}")
            chunks.append(GraphChunk(uuid.UUID(str(point.id)), from_json(row)))
        graph.write(document, chunks)
    records, _, _ = driver.execute_query(
        "MATCH (e:Entity {tenant_id: $t}) RETURN count(e) AS n", t=str(indexing.TENANT)
    )
    return records[0]["n"]


@contextlib.contextmanager
def neo4j() -> Iterator[tuple[str, tuple[str, str]]]:
    """A Neo4j to load the graph into: (bolt URL, (user, password))."""
    url = os.environ.get("ATLAS_EVAL_NEO4J_URL")
    if url:
        yield (
            url,
            (
                os.environ.get("ATLAS_EVAL_NEO4J_USER", "neo4j"),
                os.environ.get("ATLAS_EVAL_NEO4J_PASSWORD", ""),
            ),
        )
        return
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    container = (
        DockerContainer(NEO4J_IMAGE)
        .with_exposed_ports(7687)
        .with_env("NEO4J_AUTH", f"neo4j/{_PASSWORD}")
        .waiting_for(LogMessageWaitStrategy("Started.").with_startup_timeout(120))
    )
    with container:
        host, port = container.get_container_host_ip(), container.get_exposed_port(7687)
        yield f"bolt://{host}:{port}", ("neo4j", _PASSWORD)


@contextlib.contextmanager
def loaded(client: QdrantClient) -> Iterator[tuple[str, tuple[str, str]]]:
    """A Neo4j holding the corpus's graph."""
    with neo4j() as (url, auth):
        driver = GraphDatabase.driver(url, auth=auth)
        try:
            count = load(client, driver)
        finally:
            driver.close()
        logger.info("Loaded %d entities into %s", count, url)
        yield url, auth
