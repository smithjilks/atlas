"""Finding the chunks of a workspace's documents that can answer a question.

Dense vectors match meaning (a paraphrase finds its passage) but blur exact tokens: a policy code,
a product name or a figure. BM25 term weights match those exactly but miss paraphrases. Hybrid
search runs both inside Qdrant, each filtered to the tenant, and fuses the two rankings with
reciprocal rank fusion (RRF): a chunk scores by its rank in each list, 1 / (k + rank), so neither
list's raw scores, which aren't comparable, have to be.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from qdrant_client import QdrantClient, models

from atlas_ai.config import Settings

EVERYONE = "everyone"
# The worker stores two vectors per chunk under these names.
DENSE = "dense"
SPARSE = "bm25"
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
        collection: str,
        embedder: QueryEmbedder,
        limit: int = 6,
        min_score: float = 0.0,
        groups: Sequence[str] = (EVERYONE,),
        sparse: SparseQueryEncoder | None = None,
    ) -> None:
        self._client = client
        self._collection = collection
        self._embedder = embedder
        self._limit = limit
        self._min_score = min_score
        self._groups = list(groups)
        self._sparse = sparse

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        if not self._client.collection_exists(self._collection):
            return []
        where = models.Filter(
            must=[
                models.FieldCondition(
                    key="tenant_id", match=models.MatchValue(value=str(tenant_id))
                ),
                models.FieldCondition(key="acl_groups", match=models.MatchAny(any=self._groups)),
            ]
        )
        dense = self._embedder.embed(question)
        if self._sparse is None:
            result = self._client.query_points(
                self._collection,
                query=dense,
                using=DENSE,
                query_filter=where,
                limit=self._limit,
                score_threshold=self._min_score,
                with_payload=True,
            )
        else:
            result = self._client.query_points(
                self._collection,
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
        return [_passage(point.score, point.payload or {}) for point in result.points]


def _passage(score: float, payload: dict) -> Passage:
    return Passage(
        document_id=str(payload.get("document_id", "")),
        filename=str(payload.get("filename", "")),
        heading_path=tuple(payload.get("heading_path") or ()),
        pages=tuple(int(p) for p in payload.get("pages") or ()),
        section_id=payload.get("section_id"),
        text=str(payload.get("text", "")),
        score=float(score),
    )


def build_retriever(settings: Settings, client: QdrantClient) -> Retriever:
    """The retrieval pipeline the settings describe, over ``client``'s collection."""
    return QdrantRetriever(
        client,
        settings.qdrant_collection,
        QueryEmbedder(settings.embedding_model),
        settings.retrieval_limit,
        settings.min_score,
        sparse=SparseQueryEncoder(settings.sparse_model) if settings.hybrid else None,
    )
