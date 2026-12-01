"""The ingestion use case: fetch an uploaded file, parse it, store the result."""

import hashlib
import logging
from dataclasses import dataclass

from atlas_ingest.events import DocumentUploaded
from atlas_ingest.parsing import DocumentParser, UnparseableDocumentError
from atlas_ingest.storage import ObjectStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Parsed:
    """What parsing produced, and where its output is stored."""

    parsed_key: str
    page_count: int
    text_length: int


def parsed_key(event: DocumentUploaded) -> str:
    """Where a file's parsed output lives: by tenant and content hash, like the file itself, so
    parsing the same bytes again overwrites the same object."""
    return f"tenants/{event.tenant_id}/parsed/{event.content_hash}.docling.json"


class DocumentIngestion:
    def __init__(self, store: ObjectStore, parser: DocumentParser) -> None:
        self._store = store
        self._parser = parser

    def ingest(self, event: DocumentUploaded) -> Parsed:
        """Parses the event's file and stores Docling's document next to it.

        Raises UnparseableDocumentError for files that can never be parsed; any other error
        (storage unreachable, say) is worth retrying.
        """
        data = self._store.get(event.storage_key)
        if hashlib.sha256(data).hexdigest() != event.content_hash:
            raise UnparseableDocumentError(
                f"{event.storage_key}: stored bytes don't match the uploaded file's hash"
            )
        parsed = self._parser.parse(event.filename, data)
        key = parsed_key(event)
        self._store.put(key, parsed.docling_json, "application/json")
        logger.info(
            "Parsed document %s: %d pages, %d characters",
            event.document_id,
            parsed.page_count,
            parsed.text_length,
        )
        return Parsed(key, parsed.page_count, parsed.text_length)
