# ingest-worker

Python worker that consumes document events from Kafka, parses and chunks documents, and indexes
them.

For each `DocumentUploaded` event it fetches the file from object storage (the event is a claim
check: it carries the storage key, not the bytes), checks the bytes against the uploaded hash,
parses it with [Docling](https://github.com/docling-project/docling) and stores Docling's
document as JSON at `tenants/<tenant>/parsed/<sha256>.docling.json`. Docling keeps the structure
(headings, sections, tables, pages) that chunking uses. PDFs go through Docling's layout model;
DOCX and HTML are read from their markup. Files that can't be parsed are reported as failed.

It then makes the document searchable (see [Search index](#search-index)), and only then reports
it as parsed.

PyTorch comes from its CPU-only index (see `pyproject.toml`); Docling and the embedding model
download their weights to `~/.cache/huggingface` on first use.

```bash
uv sync
uv run atlas-ingest   # consumes until Ctrl+C / SIGTERM
uv run pytest         # integration tests start Kafka, Postgres, RustFS and Qdrant in Docker
uv run atlas-search --tenant <tenant id> "How many days of leave do we get?"
```

## Search index

1. **Chunking** (`chunking.py`) follows the document's structure. A section is the text under one
   heading; chunks never cross a section, so each is about one topic. Sentences are packed into
   chunks of up to 500 tokens, counted with the embedding model's own tokenizer with the heading
   path included, and each chunk repeats the last ~15% of the one before so a sentence near a
   boundary keeps its context. Tables are chunks of their own, split by rows under a repeated
   header when too long.
2. **Embedding** (`embeddings.py`): `BAAI/bge-small-en-v1.5` on the CPU, 384 dimensions, in
   batches, normalised so cosine similarity is a dot product. The heading path is embedded with
   each chunk.
   **Sparse vectors** (`Bm25Encoder`): each chunk also gets BM25 term weights from fastembed's
   `Qdrant/bm25` (words lower-cased, stemmed, stop words dropped, weighted by how often they appear
   against the chunk's length). Qdrant applies each word's rarity (IDF) at search time. Dense
   vectors find paraphrases; sparse ones find exact codes, names and numbers that an embedding
   blurs.
3. **Parent sections** go to `ingest.sections` in Postgres. A section of up to 1000 tokens
   (`parent_max_tokens`) is also stored whole with each of its chunks (`section_text`), so the AI
   service can hand the model the whole section around a chunk it found without another lookup.
4. **Vectors** go to the Qdrant collection `atlas_chunks`, one for all tenants, as two named
   vectors per point: `dense` and `bm25`. `tenant_id` has a
   tenant-partitioned payload index, and every search filters on the tenant and the caller's
   groups (`acl_groups`, `everyone` until documents can be shared more narrowly) inside the vector
   search, so another tenant's chunks are never considered. Each point carries the chunk text,
   heading path, pages, file name and its section id.

Ids derive from the document, its content hash and the position, so indexing a version again
overwrites it; a new version's chunks are written before the old version's are removed.

### Index versions

The collection is versioned for switching embedding models without downtime
([details](../docs/embedding-fine-tuning.md)). `atlas_chunks` is an alias for the live version
(`atlas_chunks_v1`, `_v2`, ...), and each version records its embedding model. While a reindex
builds the next version (`atlas_chunks_next`), every upload is written to both versions, each
embedded with its own model, and so is the previous version (`atlas_chunks_previous`) until it
is retired, so a rollback loses nothing. `atlas-reindex` builds, promotes, rolls back, abandons,
retires and drops versions:

```bash
make reindex model=atlas-bge-small-ft-<digest>   # runs atlas-reindex build in this container
make reindex-status
make reindex-promote
make reindex-rollback
make reindex-retire
```

On first start the worker moves a collection made before versions existed into `atlas_chunks_v1`.

A collection created before sparse vectors existed is refused at startup (`OutdatedCollectionError`)
rather than half-used. Locally, start over with `make clean && make up` and upload or seed the
documents again.

## Knowledge graph

With `NEO4J_URL` set, indexing also builds a knowledge graph of each document, for questions that
chain facts across documents ("who signs a contractor's statement of work, and how much can they
approve?").

1. The worker asks core for the workspace's model (`GET /internal/tenants/{id}/model-access`,
   with the worker token `ATLAS_WORKER_TOKEN`). Extraction runs on the workspace's own provider
   and key; a workspace without a model gets no graph, and its documents are still searchable.
2. The model reads each chunk (with its heading path) and lists the entities it names (roles,
   teams, systems, documents, groups of people, places, topics) and the relations it states
   between them (`SIGNS`, `APPROVES`, `OWNS`...). Up to `extraction_concurrency` chunks at once.
3. Neo4j stores them per tenant:
   `(:Entity)-[:MENTIONED_IN]->(:Chunk)` and `(:Entity)-[:RELATED {type, chunk_id}]->(:Entity)`.
   A `Chunk` node has its Qdrant point's id, so a graph query ends in passages the AI service
   reads from the vector index. Entities are shared by every document of the tenant that names
   them, which is what lets a question hop from one document to another.

Before writing, entity names are resolved, so documents that name one thing differently still
meet: names are normalised (lower case, no leading "the", the last word singular, a trailing
"team" dropped: "The People Team" is "people"), and a name that is still new is compared by
embedding with the tenant's entities of the same type. At cosine 0.94 or more
(`entity_similarity`) it joins the existing entity: "human resources portal" joins "HR portal"
(0.95), while "secondary on-call engineer" stays apart from "primary on-call engineer" (0.93).

Writing a document's part of the graph is one transaction that first removes what an earlier
version wrote, and entities no chunk mentions any more are deleted. A key or model the provider
refuses means no graph for that document; rate limits and outages fail the event so it is retried.

## How it consumes

- core publishes `DocumentUploaded` events through its outbox; Debezium puts them on
  `atlas.document.events`, keyed by document id, with `id`, `eventType` and `tenantId` headers.
- Every worker instance joins the consumer group `atlas-ingest`, so each event goes to one
  instance and partitions are shared out between them. Events for one document share a key, so
  they arrive in order.
- Delivery is at least once. The offset is committed only after an event is handled; a crash, or
  a handler error (which stops the worker), means the event is delivered again on restart.
- Events of types the worker doesn't handle are logged and skipped.
- Processing is idempotent. The worker records each document id and content hash it has finished
  with (parsed, or failed for good) in `ingest.processed_documents`, and skips later deliveries of
  the same document version. The record is written after the work, so a crash in between repeats
  the work (its output overwrites the same object) rather than losing it.

## What it reports

Once it has finished with a document version, the worker publishes a `DocumentStatusChanged`
event on `atlas.document.status` (keyed by document id, same headers as above) and waits for
Kafka to acknowledge it before recording the version as done. Core consumes it and marks the
document `PARSED` (with its page count) or `FAILED` (with the reason).

```json
{"version": 1, "documentId": "…", "tenantId": "…", "contentHash": "…", "status": "PARSED",
 "pageCount": 12, "reason": null, "occurredAt": "2026-12-02T09:00:00Z"}
```

A crash after publishing but before recording means the event can be published twice; core
ignores news about a document that has already moved on.

## Dead letters

Events that can never succeed go to `atlas.document.events.dlq` instead of blocking the events
behind them:

- a file that can't be parsed (corrupt, encrypted, empty of text); it is also reported `FAILED`;
- an event that doesn't match the `DocumentUploaded` contract.

The event is copied unchanged, with its original `id`, `eventType` and `tenantId` headers plus
`dlq.topic`, `dlq.partition`, `dlq.offset`, `dlq.error`, `dlq.reason` and `dlq.at`. To look at
them:

```bash
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 \
  --topic atlas.document.events.dlq --from-beginning --property print.headers=true
```

Other errors (storage or Postgres unreachable) are presumed temporary: the worker stops without
committing, and the event is delivered again when it restarts.

## Database

The worker has its own role (`POSTGRES_INGEST_USER`) and schema, `ingest`, in the shared Postgres;
it can't see core's tables. `infra/postgres/init/30-ingest.sh` creates both when the volume is
first initialised, and is safe to run again. On an existing volume, add the two variables from
`.env.example` to `.env`, run `make up` (which gives the container the new variables), then:

```bash
docker compose exec postgres sh /docker-entrypoint-initdb.d/30-ingest.sh
```

The worker applies its migrations (`src/atlas_ingest/migrations`, plain SQL with a
`.rollback.sql` each, run by yoyo) when it starts.

## Settings

Environment variables (or `.env` in this folder):

| Variable                              | Default                 |
| ------------------------------------- | ----------------------- |
| `ATLAS_INGEST_KAFKA_BOOTSTRAP_SERVERS` | `localhost:29092`       |
| `ATLAS_INGEST_KAFKA_GROUP_ID`          | `atlas-ingest`          |
| `ATLAS_INGEST_DOCUMENT_EVENTS_TOPIC`   | `atlas.document.events` |
| `ATLAS_INGEST_DOCUMENT_STATUS_TOPIC`   | `atlas.document.status` |
| `ATLAS_INGEST_DEAD_LETTER_TOPIC`       | `atlas.document.events.dlq` |
| `ATLAS_INGEST_LOG_LEVEL`               | `INFO`                  |
| `ATLAS_INGEST_PARSE_OCR`               | `false` (OCR for scanned PDFs) |
| `ATLAS_INGEST_QDRANT_COLLECTION`       | `atlas_chunks` (the live version's alias) |
| `ATLAS_INGEST_EMBEDDING_MODEL`         | `BAAI/bge-small-en-v1.5` |
| `ATLAS_INGEST_CHUNK_MAX_TOKENS`        | `500`                   |
| `ATLAS_INGEST_CHUNK_OVERLAP`           | `0.15`                  |
| `ATLAS_INGEST_EXTRACTION_CONCURRENCY`  | `4` (chunks extracted at once) |
| `ATLAS_INGEST_EXTRACTION_MAX_TOKENS`   | `2048`                  |
| `ATLAS_INGEST_ENTITY_SIMILARITY`       | `0.94`                  |
| `ATLAS_INGEST_OLLAMA_ALLOWED_HOSTS`    | `localhost,127.0.0.1,host.docker.internal,ollama` |

`QDRANT_URL` (default `http://localhost:6333`) and the database settings are shared too: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`,
`POSTGRES_INGEST_USER` and `POSTGRES_INGEST_PASSWORD`. S3 settings are shared with core: `S3_ENDPOINT`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and
`S3_BUCKET_DOCUMENTS`, read from the repo-root `.env` (each can be overridden with an
`ATLAS_INGEST_` prefix).

The graph reads `NEO4J_URL` (empty turns it off), `NEO4J_USER`, `NEO4J_PASSWORD`, `CORE_URL`
(default `http://localhost:8081`) and `ATLAS_WORKER_TOKEN` the same way.

With Docker Desktop on Linux, set `TESTCONTAINERS_RYUK_DISABLED=true` if Testcontainers can't
mount the Docker socket for its cleanup container.
