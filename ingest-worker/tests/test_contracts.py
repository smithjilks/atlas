"""The worker's side of the event contracts in contracts/events: it can read every example of what
core publishes, and what it publishes matches its schema. Core runs the mirror-image tests."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from jsonschema import Draft202012Validator

from atlas_ingest.events import DocumentStatusChanged, DocumentUploaded

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts" / "events"


def schema(name: str) -> dict:
    return json.loads((CONTRACTS / f"{name}.schema.json").read_text())


def errors(name: str, instance: dict) -> list[str]:
    validator = Draft202012Validator(
        schema(name), format_checker=Draft202012Validator.FORMAT_CHECKER
    )
    return [error.message for error in validator.iter_errors(instance)]


@pytest.mark.parametrize("example", schema("document-uploaded.v1")["examples"])
def test_the_worker_reads_every_document_uploaded_example(example: dict) -> None:
    assert errors("document-uploaded.v1", example) == []

    event = DocumentUploaded.model_validate_json(json.dumps(example))

    assert str(event.document_id) == example["documentId"]
    assert event.storage_key == example["storageKey"]


@pytest.mark.parametrize(
    ("status", "page_count", "reason"), [("PARSED", 12, None), ("FAILED", None, "corrupt")]
)
def test_document_status_changed_as_the_worker_publishes_it_matches_its_schema(
    status: str, page_count: int | None, reason: str | None
) -> None:
    event = DocumentStatusChanged(
        document_id=uuid4(),
        tenant_id=uuid4(),
        content_hash="c" * 64,
        status=status,
        page_count=page_count,
        reason=reason,
        occurred_at=datetime.now(UTC),
    )

    assert errors("document-status-changed.v1", json.loads(event.to_json())) == []


def test_the_schema_rejects_a_status_core_does_not_know() -> None:
    example = dict(schema("document-status-changed.v1")["examples"][0])
    example["status"] = "INDEXED"
    example["tenantId"] = "not-a-uuid"

    assert len(errors("document-status-changed.v1", example)) == 2


@pytest.mark.parametrize("name", ["document-uploaded.v1", "document-status-changed.v1"])
def test_schema_examples_are_valid(name: str) -> None:
    Draft202012Validator.check_schema(schema(name))
    for example in schema(name)["examples"]:
        assert errors(name, example) == []
