"""Making a parsed document searchable: chunk, embed (dense and sparse), store sections, index,
and (when a graph is configured) extract its entities."""

import logging

from atlas_ingest.chunking import Tokenizer, chunk
from atlas_ingest.embeddings import Embedder, SparseEncoder
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.graph import GraphIndexing
from atlas_ingest.index import ChunkIndex, ChunkVectors, IndexedDocument
from atlas_ingest.parsing import ParsedDocument
from atlas_ingest.sections import SectionStore

logger = logging.getLogger(__name__)


class DocumentIndexing:
    """Every step is repeatable: sections and points are keyed by document version and
    position, so indexing the same version again overwrites rather than duplicates."""

    def __init__(
        self,
        tokenizer: Tokenizer,
        embedder: Embedder,
        sparse: SparseEncoder,
        sections: SectionStore,
        index: ChunkIndex,
        max_tokens: int = 500,
        overlap: float = 0.15,
        parent_max_tokens: int = 1000,
        graph: GraphIndexing | None = None,
    ) -> None:
        self._tokenizer = tokenizer
        self._embedder = embedder
        self._sparse = sparse
        self._sections = sections
        self._index = index
        self._max_tokens = max_tokens
        self._overlap = overlap
        self._parent_max_tokens = parent_max_tokens
        self._graph = graph

    def index(self, event: DocumentUploaded, parsed: ParsedDocument) -> int:
        """Indexes the document and returns how many chunks it has."""
        chunked = chunk(parsed.blocks, self._tokenizer, self._max_tokens, self._overlap)
        document = IndexedDocument(
            event.tenant_id, event.document_id, event.content_hash, event.filename
        )
        texts = [c.embedding_text for c in chunked.chunks]
        vectors = [
            ChunkVectors(dense, sparse)
            for dense, sparse in zip(
                self._embedder.embed_documents(texts),
                self._sparse.encode_documents(texts),
                strict=True,
            )
        ]
        # A short enough section travels with each of its chunks, so answering can read the whole
        # section around a chunk it found without another lookup.
        parents = {
            section.index: section.text
            for section in chunked.sections
            if self._tokenizer.count(section.text) <= self._parent_max_tokens
        }
        self._sections.replace(document, chunked.sections)
        self._index.replace(document, chunked.chunks, vectors, parents)
        if self._graph is not None:
            self._graph.index(document, chunked.chunks)
        logger.info(
            "Indexed document %s: %d sections, %d chunks",
            event.document_id,
            len(chunked.sections),
            len(chunked.chunks),
        )
        return len(chunked.chunks)
