from uuid import UUID

from atlas_ingest.events import DocumentUploaded

# As core publishes it (captured from the outbox topic), plus a field this worker doesn't know.
PAYLOAD = b"""{"version": 1, "filename": "cdc.pdf",
"tenantId": "01a23390-052a-7259-b78c-6cb4c66e743d", "sizeBytes": 26,
"documentId": "01a23390-0749-7611-9451-da0dd7b93da0",
"storageKey": "tenants/01a23390-052a-7259-b78c-6cb4c66e743d/documents/3e7e",
"uploadedAt": "2026-12-01T21:43:26.793623216Z", "contentHash": "3e7e",
"contentType": "application/pdf", "addedLater": true}"""


def test_parses_core_document_uploaded_payload() -> None:
    event = DocumentUploaded.model_validate_json(PAYLOAD)

    assert event.document_id == UUID("01a23390-0749-7611-9451-da0dd7b93da0")
    assert event.tenant_id == UUID("01a23390-052a-7259-b78c-6cb4c66e743d")
    assert event.storage_key.startswith("tenants/")
    assert event.size_bytes == 26
    assert event.uploaded_at.year == 2026


def test_event_type_is_not_a_field() -> None:
    assert "EVENT_TYPE" not in DocumentUploaded.model_fields
