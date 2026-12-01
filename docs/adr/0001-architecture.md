# ADR 0001: Service split and internal architecture

- Status: accepted
- Date: 2026-12-01

## Context

Atlas needs an edge (authentication, rate limiting, routing, streaming) and a business layer
(users, tenants, login, documents, outbox, conversations). The first plan put both in one
Spring Boot "gateway". Spring Cloud Gateway is built to be a thin edge, and the business layer
wants blocking JPA, Liquibase and Postgres row-level security, which fit poorly in a reactive
application.

Splitting further (user-service, tenant-service, document-service) was considered and
rejected: those areas share one Postgres schema protected by row-level security, so separate
services would either share a database or need cross-service calls for every request, adding
operational cost without independent scaling.

## Decision

### Two Spring Boot services

| Service | Style | Owns |
| --- | --- | --- |
| `gateway` | Spring Cloud Gateway, reactive (WebFlux) | JWT validation, per-tenant rate limits (Redis), routing via Consul, SSE streaming. No database, no business logic |
| `core` | Spring Boot MVC + JPA, virtual threads | Users, tenants, login and token issuing, documents, outbox, conversations |

### `core`: modular monolith with hexagonal modules

- **Top level: Spring Modulith.** One module per business capability (`identity`, `tenancy`,
  `documents`, `conversations`, …), packaged by feature rather than by layer. Modules talk to
  each other only through a module's public API or through application events.
- **Inside each module: ports and adapters.** `domain` holds entities and rules; `application`
  holds use cases and the ports they depend on; `infrastructure` holds adapters (JPA, JWT, S3);
  `web` holds controllers and DTO records. Dependencies point inward:
  `web` and `infrastructure` → `application` → `domain`.
- **Pragmatic exception:** JPA annotations are allowed on domain entities, instead of keeping a
  mirror persistence class for each one. No other framework code (Spring web, HTTP, Kafka,
  S3 clients) may appear in `domain` or `application`.
- **Proportionate:** modules with real rules get full layering; a thin lookup or admin module
  may skip ports.

### `gateway`: package by concern

`config/` (routes, security, CORS), `filter/` (tenant header, correlation ID, logging) and
`ratelimit/` (tenant key resolver). There is no domain, so no layered architecture.

### Python services

`ai-service` defines ports for the LLM provider, the vector store and the graph store, so
models and stores can be swapped or routed (Day 12 model router, provider fallback).

### Enforcement

- Spring Modulith `ApplicationModules.verify()` test: no illegal dependencies between modules.
- ArchUnit tests in `core`:
  - `domain` depends on nothing outside the domain except JPA annotations and the shared kernel;
  - `application` does not depend on `infrastructure` or `web`;
  - controllers live only in `web` and are not used by other layers;
  - adapters in `infrastructure` are not referenced by `domain` or `application`.
- ArchUnit tests in `gateway`: filters and configuration do not depend on each other's internals,
  and no persistence libraries are on the classpath.

## Consequences

- Each Spring service uses the programming model that suits it: reactive at the edge, blocking
  JPA with virtual threads for the business data.
- Business rules live in one place and are testable without a database or HTTP.
- A module can later be extracted into its own service along a boundary that already exists.
- Cost: more packages and some interface boilerplate, and two Java services to build and deploy.
