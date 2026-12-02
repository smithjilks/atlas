"""Finding the chunks of a workspace's documents that can answer a question."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from qdrant_client import QdrantClient, models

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


class QdrantRetriever:
    """Searches only the asking workspace's chunks: the tenant filter is applied inside the vector
    search, so another workspace's closer match is never considered."""

    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        embedder: QueryEmbedder,
        limit: int = 6,
        min_score: float = 0.0,
        groups: Sequence[str] = (EVERYONE,),
    ) -> None:
        self._client = client
        self._collection = collection
        self._embedder = embedder
        self._limit = limit
        self._min_score = min_score
        self._groups = list(groups)

    def retrieve(self, tenant_id: UUID, question: str) -> list[Passage]:
        if not self._client.collection_exists(self._collection):
            return []
        result = self._client.query_points(
            self._collection,
            query=self._embedder.embed(question),
            using=DENSE,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="tenant_id", match=models.MatchValue(value=str(tenant_id))
                    ),
                    models.FieldCondition(
                        key="acl_groups", match=models.MatchAny(any=self._groups)
                    ),
                ]
            ),
            limit=self._limit,
            score_threshold=self._min_score,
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
