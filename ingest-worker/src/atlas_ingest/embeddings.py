"""Turning text into vectors, run locally on the CPU: dense vectors from a sentence-transformers
model for meaning, and sparse BM25 term weights for exact words, codes and names."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

DEFAULT_MODEL = "BAAI/bge-small-en-v1.5"
SPARSE_MODEL = "Qdrant/bm25"
# BGE models retrieve better when a short question carries this instruction; passages don't.
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        """One unit-length vector per text, in order."""
        ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Embeds in batches so a long document doesn't hold every vector's activations at once.
    Vectors are normalised, so cosine similarity is a dot product."""

    def __init__(
        self,
        model_name: str = DEFAULT_MODEL,
        batch_size: int = 32,
        query_instruction: str | None = None,
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self._model: SentenceTransformer = SentenceTransformer(model_name, device="cpu")
        self._batch_size = batch_size
        if query_instruction is None:
            query_instruction = BGE_QUERY_INSTRUCTION if "bge" in model_name.lower() else ""
        self._query_instruction = query_instruction

    @property
    def dimension(self) -> int:
        return int(self._model.get_embedding_dimension())

    @property
    def max_tokens(self) -> int:
        return int(self._model.max_seq_length)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([self._query_instruction + text])[0]

    def tokenizer(self) -> "ModelTokenizer":
        return ModelTokenizer(self._model)


class ModelTokenizer:
    """Counts tokens the way the embedding model does, for sizing chunks."""

    def __init__(self, model: "SentenceTransformer") -> None:
        self._tokenizer = model.tokenizer

    def count(self, text: str) -> int:
        return len(self._tokenizer(text, add_special_tokens=False)["input_ids"])


@dataclass(frozen=True)
class SparseVector:
    """Term ids and their weights; terms the text doesn't contain are left out."""

    indices: list[int]
    values: list[float]


class SparseEncoder(Protocol):
    def encode_documents(self, texts: Sequence[str]) -> list[SparseVector]: ...

    def encode_query(self, text: str) -> SparseVector: ...


class Bm25Encoder:
    """BM25 term weights: each word, lower-cased and stemmed, weighted by how often it appears
    against the text's length. The other half of BM25, how rare a word is across the collection,
    is applied by Qdrant at search time (the IDF modifier), so it stays right as documents come and
    go. A query's terms all weigh 1."""

    def __init__(self, model_name: str = SPARSE_MODEL) -> None:
        from fastembed import SparseTextEmbedding

        self._model = SparseTextEmbedding(model_name)

    def encode_documents(self, texts: Sequence[str]) -> list[SparseVector]:
        return [_sparse(e) for e in self._model.embed(list(texts))] if texts else []

    def encode_query(self, text: str) -> SparseVector:
        return _sparse(next(iter(self._model.query_embed(text))))


def _sparse(embedding) -> SparseVector:
    return SparseVector([int(i) for i in embedding.indices], [float(v) for v in embedding.values])
