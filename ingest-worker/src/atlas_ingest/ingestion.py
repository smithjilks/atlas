"""The ingestion use case: fetch an uploaded file, parse it, store the result, index it."""

import hashlib
import logging
from dataclasses import dataclass

from atlas_ingest import telemetry
from atlas_ingest.corpus import CorpusVersions
from atlas_ingest.events import DocumentUploaded
from atlas_ingest.indexing import DocumentIndexing
from atlas_ingest.parsing import DocumentParser, UnparseableDocumentError
from atlas_ingest.storage import ObjectStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Parsed:
    """What parsing produced, and where its output is stored."""

    parsed_key: str
    page_count: int
    text_length: int
    chunk_count: int = 0


def parsed_key(event: DocumentUploaded) -> str:
    """Where a file's parsed output lives: by tenant and content hash, like the file itself, so
    parsing the same bytes again overwrites the same object."""
    return f"tenants/{event.tenant_id}/parsed/{event.content_hash}.docling.json"


class DocumentIngestion:
    def __init__(
        self,
        store: ObjectStore,
        parser: DocumentParser,
        indexing: DocumentIndexing | None = None,
        corpus: CorpusVersions | None = None,
    ) -> None:
        self._store = store
        self._parser = parser
        self._indexing = indexing
        self._corpus = corpus

    def ingest(self, event: DocumentUploaded) -> Parsed:
        """Parses the event's file, stores Docling's document next to it, and indexes it for
        search.

        Raises UnparseableDocumentError for files that can never be parsed; any other error
        (storage unreachable, say) is worth retrying.
        """
        data = self._store.get(event.storage_key)
        if hashlib.sha256(data).hexdigest() != event.content_hash:
            raise UnparseableDocumentError(
                f"{event.storage_key}: stored bytes don't match the uploaded file's hash"
            )
        with telemetry.span("parse", **{"atlas.document.bytes": len(data)}) as parsing:
            parsed = self._parser.parse(event.filename, data)
            parsing.set_attribute("atlas.document.pages", parsed.page_count)
        key = parsed_key(event)
        self._store.put(key, parsed.docling_json, "application/json")
        logger.info(
            "Parsed document %s: %d pages, %d characters",
            event.document_id,
            parsed.page_count,
            parsed.text_length,
        )
        with telemetry.span("index") as indexing:
            chunks = self._indexing.index(event, parsed) if self._indexing else 0
            indexing.set_attribute("atlas.chunks", chunks)
        if self._indexing and self._corpus:
            # Answers cached before this document was searchable may now be wrong or incomplete.
            self._corpus.bump(event.tenant_id)
        return Parsed(key, parsed.page_count, parsed.text_length, chunks)
