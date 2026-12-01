# ingest-worker

Python worker that consumes document events from Kafka, parses and chunks documents, and indexes
them.

```bash
uv sync
uv run atlas-ingest   # consumes until Ctrl+C / SIGTERM
uv run pytest         # integration tests start Kafka in Docker (Testcontainers)
```

## How it consumes

- core publishes `DocumentUploaded` events through its outbox; Debezium puts them on
  `atlas.document.events`, keyed by document id, with `id`, `eventType` and `tenantId` headers.
- Every worker instance joins the consumer group `atlas-ingest`, so each event goes to one
  instance and partitions are shared out between them. Events for one document share a key, so
  they arrive in order.
- Delivery is at least once. The offset is committed only after an event is handled; a crash, or
  a handler error (which stops the worker), means the event is delivered again on restart.
- Events of types the worker doesn't handle are logged and skipped.

## Settings

Environment variables (or `.env` in this folder):

| Variable                              | Default                 |
| ------------------------------------- | ----------------------- |
| `ATLAS_INGEST_KAFKA_BOOTSTRAP_SERVERS` | `localhost:29092`       |
| `ATLAS_INGEST_KAFKA_GROUP_ID`          | `atlas-ingest`          |
| `ATLAS_INGEST_DOCUMENT_EVENTS_TOPIC`   | `atlas.document.events` |
| `ATLAS_INGEST_LOG_LEVEL`               | `INFO`                  |

With Docker Desktop on Linux, set `TESTCONTAINERS_RYUK_DISABLED=true` if Testcontainers can't
mount the Docker socket for its cleanup container.
