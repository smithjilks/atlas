"""Finding the chunks of a workspace's documents that can answer a question.

Dense vectors match meaning (a paraphrase finds its passage) but blur exact tokens: a policy code,
a product name or a figure. BM25 term weights match those exactly but miss paraphrases. Hybrid
search runs both inside Qdrant, each filtered to the tenant, and fuses the two rankings with
reciprocal rank fusion (RRF): a chunk scores by its rank in each list, 1 / (k + rank), so neither
list's raw scores, which aren't comparable, have to be.
"""

import logging
import math
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Protocol
from uuid import UUID

from neo4j import Driver
from qdrant_client import QdrantClient, models

from atlas_ai.config import Settings

logger = logging.getLogger(__name__)

EVERYONE = "everyone"
# The worker stores two vectors per chunk under these names.
DENSE = "dense"
SPARSE = "bm25"
# Where each index version records the model its dense vectors came from.
EMBEDDING_MODEL = "embedding_model"
# BGE models retrieve better when the question carries this instruction; passages are indexed
# without it.
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@dataclass(frozen=True)
class Passage:
    document_id: str
    filename: str
    heading_path: tuple[str, ...]
    pages: tuple[int, ...]
    section_id: str | None
    text: str
    score: float
    # The whole section around the chunk, when it's short enough to have been stored with it.
    section_text: str | None = None
    # After expansion, the chunk that was matched (text is then the whole section).
    matched_text: str | None = None


class Retriever(Protocol):
    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]: ...


class QueryEmbedder:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name, device="cpu")
        self._instruction = BGE_QUERY_INSTRUCTION if "bge" in model_name.lower() else ""

    def embed(self, question: str) -> list[float]:
        vector = self._model.encode(
            [self._instruction + question], normalize_embeddings=True, convert_to_numpy=True
        )[0]
        return [float(x) for x in vector]


class SparseQueryEncoder:
    """A question's BM25 terms, encoded the way the worker encoded the chunks."""

    def __init__(self, model_name: str = "Qdrant/bm25") -> None:
        from fastembed import SparseTextEmbedding

        self._model = SparseTextEmbedding(model_name)

    def encode(self, question: str) -> models.SparseVector:
        embedding = next(iter(self._model.query_embed(question)))
        return models.SparseVector(
            indices=[int(i) for i in embedding.indices], values=[float(v) for v in embedding.values]
        )


class SearchIndex(Protocol):
    def resolve(self) -> tuple[str, QueryEmbedder]:
        """The collection to search, and the embedder its dense vectors came from."""
        ...


@dataclass(frozen=True)
class FixedIndex:
    """One collection, always searched with one model."""

    collection: str
    embedder: QueryEmbedder

    def resolve(self) -> tuple[str, QueryEmbedder]:
        return self.collection, self.embedder


class LiveIndex:
    """Whichever index version the alias points at, with that version's own embedding model.

    The worker keeps index versions as collections behind an alias, each recording the model its
    vectors came from; switching to a version built with another model changes the alias. A
    question must be embedded with the model of the collection it is compared with, so this
    resolves the alias to a collection and its model together, and searches that collection by
    name: during a switch a question goes wholly to the old version or wholly to the new one.
    The answer is kept for ``refresh_seconds``, so a switch reaches searches within that time.
    """

    def __init__(
        self,
        client: QdrantClient,
        alias: str,
        default: QueryEmbedder,
        default_model: str,
        embedder_for=QueryEmbedder,
        refresh_seconds: float = 5.0,
        clock=time.monotonic,
    ) -> None:
        self._client = client
        self._alias = alias
        self._embedders: dict[str, QueryEmbedder] = {default_model: default}
        self._default_model = default_model
        self._embedder_for = embedder_for
        self._refresh = refresh_seconds
        self._clock = clock
        self._resolved: tuple[str, str] | None = None
        self._checked = 0.0

    def resolve(self) -> tuple[str, QueryEmbedder]:
        now = self._clock()
        if self._resolved is None or now - self._checked >= self._refresh:
            resolved = self._lookup()
            if resolved != self._resolved:
                logger.info("Searching %s (embedded with %s)", *resolved)
            self._resolved = resolved
            self._checked = now
        collection, model = self._resolved
        if model not in self._embedders:
            self._embedders[model] = self._embedder_for(model)
        return collection, self._embedders[model]

    def _lookup(self) -> tuple[str, str]:
        target = next(
            (
                a.collection_name
                for a in self._client.get_aliases().aliases
                if a.alias_name == self._alias
            ),
            None,
        )
        if target is None:
            # A collection from before versions, or none yet.
            return self._alias, self._default_model
        metadata = self._client.get_collection(target).config.metadata or {}
        return target, str(metadata.get(EMBEDDING_MODEL, self._default_model))


class QdrantRetriever:
    """Searches only the asking workspace's chunks: the tenant filter is applied inside each
    search, so another workspace's closer match is never considered.

    With a sparse encoder the search is hybrid: the dense and BM25 searches each return up to
    ``limit`` chunks and RRF fuses them. ``min_score`` is a floor on dense similarity, in either
    mode; in hybrid mode it applies to the dense list only, so an exact keyword match still counts.
    """

    def __init__(
        self,
        client: QdrantClient,
        index: SearchIndex,
        limit: int = 6,
        min_score: float = 0.0,
        groups: Sequence[str] = (EVERYONE,),
        sparse: SparseQueryEncoder | None = None,
    ) -> None:
        self._client = client
        self._index = index
        self._limit = limit
        self._min_score = min_score
        self._groups = list(groups)
        self._sparse = sparse

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        collection, embedder = self._index.resolve()
        if not self._client.collection_exists(collection):
            return []
        where = models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id", match=models.MatchValue(value=str(tenant_id))
                ),
                models.FieldCondition(key="acl_groups", match=models.MatchAny(any=self._groups)),
            ]
        )
        dense = embedder.embed(question)
        if self._sparse is None:
            result = self._client.query_points(
                collection,
                query=dense,
                using=DENSE,
                query_filter=where,
                limit=self._limit,
                score_threshold=self._min_score,
                with_payload=True,
            )
        else:
            result = self._client.query_points(
                collection,
                prefetch=[
                    models.Prefetch(
                        query=dense,
                        using=DENSE,
                        filter=where,
                        limit=self._limit,
                        score_threshold=self._min_score,
                    ),
                    models.Prefetch(
                        query=self._sparse.encode(question),
                        using=SPARSE,
                        filter=where,
                        limit=self._limit,
                    ),
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=self._limit,
                with_payload=True,
            )
        return [passage(point.score, point.payload or {}) for point in result.points]


def passage(score: float, payload: dict) -> Passage:
    """A passage from a chunk's point payload, as the worker wrote it."""
    return Passage(
        document_id=str(payload.get("document_id", "")),
        filename=str(payload.get("filename", "")),
        heading_path=tuple(payload.get("heading_path") or ()),
        pages=tuple(int(p) for p in payload.get("pages") or ()),
        section_id=payload.get("section_id"),
        text=str(payload.get("text", "")),
        score=float(score),
        section_text=payload.get("section_text"),
    )


class Reranker(Protocol):
    def scores(self, question: str, passages: Sequence[Passage]) -> list[float]:
        """How relevant each passage is to the question, in order, from 0 to 1."""
        ...


class CrossEncoderReranker:
    """A cross-encoder reads the question and a passage together, so it can weigh how each word
    bears on the other; the embedding search compared two vectors made separately. That makes it
    more accurate and much slower (a model run per passage), so it re-orders a short list of
    candidates rather than searching everything."""

    def __init__(self, model_name: str, max_length: int = 512, batch_size: int = 4) -> None:
        from sentence_transformers import CrossEncoder

        self._model = CrossEncoder(model_name, device="cpu", max_length=max_length)
        # Pairs are sorted by length and run in batches; each batch is padded to its longest pair.
        # Small batches waste little padding when candidate lengths vary, as real chunks do.
        self._batch_size = batch_size

    def scores(self, question: str, passages: Sequence[Passage]) -> list[float]:
        if not passages:
            return []
        pairs = [(question, _with_headings(p)) for p in passages]
        logits = self._model.predict(pairs, batch_size=self._batch_size, show_progress_bar=False)
        return [1 / (1 + math.exp(-float(logit))) for logit in logits]


class RerankingRetriever:
    """Takes ``inner``'s candidates, re-orders them by the reranker's scores and keeps the best
    ``limit``. Passages below ``min_relevance`` are dropped, so an empty result means nothing
    relevant was found."""

    def __init__(
        self, inner: Retriever, reranker: Reranker, limit: int = 6, min_relevance: float = 0.0
    ) -> None:
        self._inner = inner
        self._reranker = reranker
        self._limit = limit
        self._min_relevance = min_relevance

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        candidates = self._inner.retrieve(tenant_id, question)
        scored = sorted(
            zip(self._reranker.scores(question, candidates), candidates, strict=True),
            key=lambda pair: pair[0],
            reverse=True,
        )
        return [
            replace(passage, score=score)
            for score, passage in scored[: self._limit]
            if score >= self._min_relevance
        ]


class SectionExpansion:
    """Hands the model each found chunk's whole section, when it's short enough to have been
    stored with the chunk: a chunk can cut a list or a rule off from the sentence that qualifies
    it. Chunks are matched and ranked as they are (small, precise); only what the model reads
    grows. A section appears once, at its best-ranked chunk's place."""

    def __init__(self, inner: Retriever) -> None:
        self._inner = inner

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        expanded: list[Passage] = []
        seen: set[str] = set()
        for passage in self._inner.retrieve(tenant_id, question):
            if passage.section_text is None or passage.section_id is None:
                expanded.append(passage)
            elif passage.section_id not in seen:
                seen.add(passage.section_id)
                expanded.append(
                    replace(passage, text=passage.section_text, matched_text=passage.text)
                )
        return expanded


def _with_headings(passage: Passage) -> str:
    """The passage as it was embedded: its heading path, then its text."""
    if not passage.heading_path:
        return passage.text
    return " > ".join(passage.heading_path) + "\n\n" + passage.text


def build_retriever(
    settings: Settings,
    client: QdrantClient,
    graph: Driver | None = None,
    embedder: "QueryEmbedder | None" = None,
) -> Retriever:
    """The retrieval pipeline the settings describe, over ``client``'s collection: a dense or
    hybrid search, plus (with a Neo4j ``graph`` driver) passages the knowledge graph reaches for
    questions about relationships, then (with a reranker model) re-ranking of the candidates, then
    (optionally) each chunk's whole section in its place."""
    reranking = bool(settings.reranker_model)
    search = QdrantRetriever(
        client,
        LiveIndex(
            client,
            settings.qdrant_collection,
            embedder or QueryEmbedder(settings.embedding_model),
            settings.embedding_model,
        ),
        settings.rerank_candidates if reranking else settings.retrieval_limit,
        settings.min_score,
        sparse=SparseQueryEncoder(settings.sparse_model) if settings.hybrid else None,
    )
    retriever: Retriever = search
    if graph is not None:
        from atlas_ai.graph import GraphRetriever, GraphSearch
        from atlas_ai.routing import GraphAugmentedRetriever, QuestionRouter

        graph_search = GraphSearch(graph, settings.graph_max_mentions)
        retriever = GraphAugmentedRetriever(
            search,
            QuestionRouter(graph_search),
            GraphRetriever(
                graph_search, client, settings.qdrant_collection, settings.graph_candidates
            ),
        )
    if reranking:
        retriever = RerankingRetriever(
            retriever,
            CrossEncoderReranker(
                settings.reranker_model, settings.reranker_max_length, settings.reranker_batch_size
            ),
            settings.retrieval_limit,
            settings.min_relevance,
        )
    return SectionExpansion(retriever) if settings.expand_sections else retriever
