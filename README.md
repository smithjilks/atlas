# Atlas

An AI assistant that answers questions from a company's own documents.
Companies upload PDFs, Confluence pages, Slack exports and code; employees chat with an
assistant that answers with citations and can take actions such as creating a Jira ticket
or querying a SQL database. Multi-tenant: every company's data stays isolated.

> Status: Day 1 of 15. The repository scaffold and local infrastructure are in place.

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
| `ingest-worker/` | Python | Consumes document events, then parses, chunks, embeds and indexes |
| `infra/` | Docker Compose (dev), Helm (Day 14) | Infrastructure as code |

The design keeps responsibilities apart: the gateway only handles cross-cutting edge
concerns, `core` owns the business data, and the Python services own the AI work and know
nothing about authentication. Each service reads all of its configuration from
environment variables, so the same image runs locally, in CI and in Kubernetes.

Architecture decisions are recorded in [`docs/adr/`](docs/adr/); start with
[ADR 0001](docs/adr/0001-architecture.md) for the service split and the internal structure of
`core` (Spring Modulith modules with hexagonal layers, enforced by ArchUnit).

## Prerequisites

- Docker with Compose v2
- [uv](https://docs.astral.sh/uv/) for the Python services
- Java 25 (`gateway` and `core` ship Maven wrappers)
- Node 22+ and pnpm
- [pre-commit](https://pre-commit.com/)

## Quick start

```bash
make env          # creates .env from .env.example
make up           # starts all infrastructure and waits until it is healthy
make test         # runs every service's tests
pre-commit install
```

Run `make` to list every command.

### Local infrastructure

| Service | Port(s) on localhost | Notes |
| --- | --- | --- |
| Postgres | 5432 | |
| Redis | 6379 | |
| Qdrant | 6333 (HTTP), 6334 (gRPC) | Dashboard at http://localhost:6333/dashboard |
| Neo4j | 7474 (browser), 7687 (Bolt) | `graph` profile, on by default in `.env` |
| Kafka | 29092 | Containers use `kafka:9092` |
| Object store (RustFS) | 9000 (S3 API), 9001 (console) | S3-compatible; replaces MinIO, which no longer publishes images |
| Consul | 8500 | UI at http://localhost:8500 |

To skip Neo4j, remove `graph` from `COMPOSE_PROFILES` in `.env`.

## Repository layout

```
atlas/
├── gateway/          Spring Cloud Gateway (edge)
├── core/             Spring Boot business API (modular monolith)
├── ai-service/       FastAPI AI service
├── ingest-worker/    Python ingestion worker
├── web/              Next.js front end
├── infra/            Kubernetes / Helm (later)
├── docs/adr/         Architecture decision records
├── compose.yaml      Local infrastructure
├── Makefile          Developer commands
└── .github/          CI workflows
```

## Development workflow

- Commits follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat(ai): …`, `fix(gateway): …`).
- CI runs only the jobs for the services a change touches.
- Pre-commit runs Ruff, Spotless (per Java service) and ESLint on staged files.
