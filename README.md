# Atlas

An AI assistant that answers questions from a company's own documents.
Companies upload PDFs, Confluence pages, Slack exports and code; employees chat with an
assistant that answers with citations and can take actions such as creating a Jira ticket
or querying a SQL database. Multi-tenant: every company's data stays isolated.

![A member asks about annual leave and opens the cited source, then asks the assistant, which searches the documents, queries company data and creates a Jira ticket once approved](docs/demo.gif)

<sub>Recorded with `make demo-gif`, answered by the free stand-in model used in tests.</sub>

## Results

Every number below was measured on this repository; the report or doc it comes from is linked.

**Answer quality** ([eval/reports/hybrid.md](eval/reports/hybrid.md); 30 golden questions,
answered and judged by Claude Haiku 5.5)

| Metric | Vector search only | Hybrid + re-ranking |
| --- | ---: | ---: |
| Faithfulness | 93.2 | 89.3 |
| Context precision | 88.3 | **94.4** |
| Context recall | 100.0 | 97.9 |
| Correct, judged 4 or 5 of 5 | 95.8 | **100.0** |
| Says "I don't know" when it should | 100.0 | 100.0 |
| Retrieval MRR | 97.9 | **100.0** |

**Safety** ([docs/threat-model.md](docs/threat-model.md)): 50 of 50 red-team prompts blocked,
and 0 of 264 normal questions blocked.

**Cost and latency** ([docs/cost-and-latency.md](docs/cost-and-latency.md); 300 questions with
the frequency of a real workspace)

| | Main model only | Answer cache + fast model |
| --- | ---: | ---: |
| Cost per question | $0.00211 | **$0.00038 (−82%)** |
| Time to answer, median (Atlas's own work) | 168 ms | **16 ms** |

**Load** (k6 through the gateway on one laptop, Docker Compose, stand-in model, 0 errors)

| Users | Answers per second | Median | p95 |
| ---: | ---: | ---: | ---: |
| 20 | 9.3 | 71 ms | 142 ms |
| 60 | 23.6 | 358 ms | 1.03 s |

**Embedding fine-tuning** ([docs/embedding-fine-tuning.md](docs/embedding-fine-tuning.md)):
dense MRR on held-out documents 90.5 → 92.2 and recall@5 on generated questions 96.3 → 98.3. The
full pipeline is unchanged (MRR 97.4), since hybrid search and re-ranking already rank the right
passage first.

**Images**: all five pass Trivy with no fixable HIGH or CRITICAL vulnerabilities.

## Architecture

```mermaid
flowchart LR
    user([Browser]) --> web[web<br/>Next.js + shadcn/ui]
    web --> gw[gateway<br/>Spring Cloud Gateway<br/>JWT check · rate limits · routing]

    gw -->|lb://core| core[core<br/>Spring Boot modular monolith<br/>identity · tenancy · documents]
    gw -->|lb://ai-service| ai[ai-service<br/>FastAPI<br/>retrieval · generation · agents]
    gw --> redis[(Redis<br/>rate limits · cache)]

    core --> pg[(Postgres<br/>users · tenants · documents · outbox)]
    core --> s3[(Object store<br/>S3 API)]

    pg -. outbox events .-> kafka{{Kafka}}
    kafka --> ingest[ingest-worker<br/>parse · chunk · embed]
    ingest --> s3
    ingest --> qd[(Qdrant<br/>vectors)]
    ingest --> neo[(Neo4j<br/>knowledge graph)]

    ai --> qd
    ai --> neo
    ai --> redis
    ai --> llm[[LLM provider]]

    consul[/Consul<br/>service registry/] -.- gw
    consul -.- core
    consul -.- ai
```

| Component | Tech | Responsibility |
| --- | --- | --- |
| `web/` | Next.js, shadcn/ui, tweakcn | Chat UI, document upload, admin views |
| `gateway/` | Spring Cloud Gateway (reactive), Spring Security | Edge: JWT validation, per-tenant rate limits, routing, streaming. No database |
| `core/` | Spring Boot (MVC + JPA), Spring Modulith, Liquibase | Users, tenants, login, document uploads, outbox, conversations |
| `ai-service/` | Python, FastAPI | All AI logic: retrieval, prompting, generation, agents, guardrails |
| `ingest-worker/` | Python | Consumes document events, then parses, chunks, embeds and indexes; reindexes blue-green |
| `train/` | Python, sentence-transformers | Fine-tunes the embedding model on the company's documents |
| `infra/` | Docker Compose (dev), Helm (Kubernetes) | Infrastructure as code |

The design keeps responsibilities apart: the gateway only handles cross-cutting edge
concerns, `core` owns the business data, and the Python services own the AI work and know
nothing about authentication. Each service reads all of its configuration from
environment variables, so the same image runs locally, in CI and in Kubernetes.

## Prerequisites

- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) for the Python services
- For Kubernetes only: [k3d](https://k3d.io), Helm and kubectl
- Java 25 (`gateway` and `core` ship Maven wrappers)
- Node 22+ and pnpm
- [pre-commit](https://pre-commit.com/)

## Quick start

```bash
make env          # creates .env from .env.example
make up           # builds the application images, starts everything and waits until it is healthy
make seed         # uploads sample documents into two workspaces
make test         # runs every service's tests
pre-commit install
```

Then open http://localhost:3000. Run `make` to list every command.

`make up` runs the whole system in Docker: the infrastructure below plus core (8081), the gateway
(8080), the AI service (8000), the ingestion worker and the web app (3000), each built from its
own `Dockerfile`. The first start downloads the embedding, re-ranking and Docling models into the
`model-cache` volume, so it takes a few minutes; later starts reuse them, and `make up` rebuilds
only images whose code changed.

To work on one application with its own reload loop, run `make infra` (the infrastructure only)
and start the applications on the host as each one's README describes, or stop the container
you're replacing (`docker compose stop web`) and run that one on the host.

### Local infrastructure

| Service | Port(s) on localhost | Notes |
| --- | --- | --- |
| Postgres | 5432 | Logical WAL on, for Debezium |
| Redis | 6379 | |
| Qdrant | 6333 (HTTP), 6334 (gRPC) | Dashboard at http://localhost:6333/dashboard |
| Neo4j | 7474 (browser), 7687 (Bolt) | `graph` profile, on by default in `.env` |
| Kafka | 29092 | Containers use `kafka:9092` |
| Kafka Connect (Debezium) | 8083 (REST) | Streams the outbox table to Kafka; `make connector` shows its status |
| Object store (RustFS) | 9000 (S3 API), 9001 (console) | S3-compatible; replaces MinIO, which no longer publishes images |
| Consul | 8500 | UI at http://localhost:8500 |
| Mailpit | 1025 (SMTP), 8025 (inbox) | Catches every email core sends; read them at http://localhost:8025 |

To skip Neo4j, remove `graph` from `COMPOSE_PROFILES` in `.env`.

The `observability` profile adds Jaeger (traces, http://localhost:16686) and Langfuse (model
calls, http://localhost:3100); add it to `COMPOSE_PROFILES` and set `ATLAS_TRACING_ENABLED=true`
(see [docs/observability.md](docs/observability.md)). `make k8s-up` runs the same images on a
local k3d cluster ([docs/kubernetes.md](docs/kubernetes.md)).

For a workspace that wants no provider key, the `local-llm` profile runs Ollama on port 11434:
`docker compose --profile local-llm up -d ollama`, then
`docker compose exec ollama ollama pull llama3.2`, and choose Ollama in Settings with the address
`http://ollama:11434`.

`make load-test` runs a k6 load test of Ask through the gateway (after `make seed`); the
`Load test` workflow runs the same on the whole stack, started by hand from the Actions tab.

A Postgres volume created before change data capture was added lacks the Debezium role and
publication: run `make cdc-setup` once (it is safe to repeat), after adding `POSTGRES_CDC_USER`
and `POSTGRES_CDC_PASSWORD` from `.env.example` to `.env`.

## Repository layout

```
atlas/
├── gateway/          Spring Cloud Gateway (edge)
├── core/             Spring Boot business API (modular monolith)
├── ai-service/       FastAPI AI service
├── ingest-worker/    Python ingestion worker
├── eval/             Golden set, evaluation harness and benchmarks
├── train/            Embedding model fine-tuning
├── models/           Fine-tuned models (built locally, not committed)
├── web/              Next.js front end
├── infra/            Compose support: Postgres init, Debezium connector, seed data, load test
├── deploy/helm/      Helm chart (docs/kubernetes.md)
├── docs/adr/         Architecture decision records
├── compose.yaml      Local infrastructure
├── Makefile          Developer commands
└── .github/          CI workflows
```

## Development workflow

- Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat(ai): …`, `fix(gateway): …`).
- CI runs only the jobs for the services a change touches.
- Pre-commit runs Ruff, Spotless (per Java service) and ESLint on staged files.
