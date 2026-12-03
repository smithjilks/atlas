# Observability: traces and model calls

Every service sends OpenTelemetry traces, so one request can be followed from the browser's
request to the web app, through the gateway and the AI service, to the model call and back. The
same spans go to two places:

- **Jaeger** shows each trace as a timeline of spans, across services.
- **Langfuse** shows the model calls (generations) with their model, tokens and timing, so slow
  or expensive answers can be found by workspace, model or route.

Tracing is off by default and costs nothing when off.

## Turning it on locally

Add `observability` to `COMPOSE_PROFILES` and set `ATLAS_TRACING_ENABLED=true` in `.env`, then
`make up`. The profile starts:

| Service | Address | Notes |
| --- | --- | --- |
| Jaeger | http://localhost:16686 | Receives OTLP/HTTP on 4318; keeps traces in memory |
| Langfuse | http://localhost:3100 | Sign in with `LANGFUSE_INIT_USER_EMAIL` / `LANGFUSE_INIT_USER_PASSWORD` |

Langfuse needs ClickHouse (started by the profile) and reuses the stack's Postgres (its own
`langfuse` database and role, created by a one-shot job), Redis (database 1) and object store
(a `langfuse` bucket). Its project is created on first start with `LANGFUSE_PUBLIC_KEY` and
`LANGFUSE_SECRET_KEY`, the keys the services send with; clear `LANGFUSE_SECRET_KEY` to send
traces to Jaeger only.

For an application running on the host instead of in Docker, the same `.env` points it at
`http://localhost:4318/v1/traces` and `http://localhost:3100`.

## What each service traces

| Service | How | Spans |
| --- | --- | --- |
| web | Next.js's own instrumentation, registered in `instrumentation.ts` | Each request, rendering and route handlers; `fetch` calls to the gateway, which send `traceparent` (`lib/api/trace-headers.ts`) |
| gateway, core | `spring-boot-starter-opentelemetry` (Micrometer Tracing with the OpenTelemetry bridge) | Each request, the route to the AI service or core, Redis and JDBC calls; trace ids in every log line |
| ai-service | FastAPI's built-in telemetry, the Anthropic SDK's own spans, and `atlas_ai/telemetry.py` | Each request (continuing the gateway's trace), the guard, the answer cache, retrieval, and every model call |
| ingest-worker | `atlas_ingest/telemetry.py` | One trace per document event: parsing, embedding and storing, entity extraction and its model calls |

Model calls follow the OpenTelemetry GenAI conventions (`gen_ai.provider.name`,
`gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`), which is what
makes Langfuse show them as generations. Anthropic calls are traced by the Anthropic SDK itself;
calls to OpenAI, DeepSeek and Ollama (through the OpenAI-compatible API) get the same span from
`telemetry.generation`. An answer the member stops is marked `atlas.stopped` rather than failed.

An upload's trace ends at core: Debezium relays the outbox without a trace context, so the
worker starts a new trace for each document event.

## What spans never hold

Spans carry timings, names, ids, model names and token counts. They never carry questions,
documents, passages or answers: the Anthropic SDK runs in its metadata-only mode, and Atlas's own
spans add no content. The telemetry tests check this.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `ATLAS_TRACING_ENABLED` | `false` | Send spans at all |
| `ATLAS_TRACING_SAMPLING` | `1.0` | Share of traces the gateway and core keep (the Python services and web follow the caller's decision) |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | `http://localhost:4318/v1/traces` | Where spans go (OTLP/HTTP) |
| `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | | Also send to Langfuse, when all three are set (Python services) |

In Kubernetes the chart sets these in its ConfigMap; production points the endpoint at an
OpenTelemetry Collector and samples 10% of traces (see [kubernetes.md](kubernetes.md)).
