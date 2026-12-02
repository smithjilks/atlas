# Contracts

JSON Schemas for the events services exchange over Kafka. Each side tests against them: core
checks that what it publishes matches and that it can read every example the worker's schema
gives, and the ingestion worker does the same from its side. A change that breaks the other
service fails a build before it reaches Kafka.

| Event | Topic | Producer | Consumer |
| ----- | ----- | -------- | -------- |
| [`DocumentUploaded` v1](events/document-uploaded.v1.schema.json) | `atlas.document.events` | core (outbox → Debezium) | ingest-worker |
| [`DocumentStatusChanged` v1](events/document-status-changed.v1.schema.json) | `atlas.document.status` | ingest-worker | core |

Rules for changing one:

- Adding an optional field is compatible: consumers ignore fields they don't know
  (`additionalProperties` stays `true`).
- Renaming or removing a field, or making a new field required, is a new version: add a
  `*.v2.schema.json`, publish both until every consumer reads v2, then retire v1.
