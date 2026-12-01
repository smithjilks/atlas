"""Events the worker consumes, as published by core through its outbox."""

from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


@dataclass(frozen=True)
class Envelope:
    """One Kafka record: routing headers plus the raw JSON payload.

    ``event_id`` comes from the outbox row, so a redelivered event carries the same id.
    """

    topic: str
    partition: int
    offset: int
    key: str | None
    event_id: str | None
    event_type: str | None
    tenant_id: str | None
    payload: bytes


class DocumentUploaded(BaseModel):
    """A new document is stored and waiting to be processed (core's ``DocumentUploaded``, v1).

    A claim check: it names the object storage key, and the worker fetches the bytes itself.
    Unknown fields are ignored, so core can add fields without breaking older workers.
    """

    model_config = ConfigDict(alias_generator=to_camel, frozen=True, extra="ignore")

    EVENT_TYPE: ClassVar[str] = "DocumentUploaded"

    version: int
    document_id: UUID
    tenant_id: UUID
    filename: str
    content_type: str
    size_bytes: int
    content_hash: str
    storage_key: str
    uploaded_at: datetime


class DocumentStatusChanged(BaseModel):
    """What became of a document version: parsed, or given up on. Consumed by core.

    Part of the contract with core; add fields freely, but bump ``version`` before renaming or
    removing one.
    """

    model_config = ConfigDict(alias_generator=to_camel, frozen=True, populate_by_name=True)

    EVENT_TYPE: ClassVar[str] = "DocumentStatusChanged"

    version: int = 1
    document_id: UUID
    tenant_id: UUID
    content_hash: str
    status: Literal["PARSED", "FAILED"]
    page_count: int | None = None
    reason: str | None = None
    occurred_at: datetime

    def to_json(self) -> bytes:
        return self.model_dump_json(by_alias=True).encode()
