# core

Spring Boot (MVC + JPA) service that owns Atlas's business data: users, tenants, login and
token issuing, document uploads, the transactional outbox and conversations.

## Architecture

A modular monolith (Spring Modulith) with hexagonal layers inside each module.
See [ADR 0001](../docs/adr/0001-architecture.md) for the reasoning.

```
com.atlas.core
├── identity/            module; only this package is visible to other modules
│   ├── IdentityApi        public API other modules may call
│   ├── domain/            entities and rules (JPA annotations allowed, nothing else from Spring)
│   ├── application/       use cases + ports (interfaces the use cases depend on)
│   ├── infrastructure/    adapters that implement the ports (JPA, JWT, S3, …)
│   └── web/               controllers and request/response records
├── tenancy/             same shape
├── documents/           same shape
└── shared/              small shared kernel: TenantId, base events
```

Boundaries are enforced by tests:

- `ApplicationModules.verify()` (Spring Modulith) fails on illegal dependencies between modules.
- ArchUnit rules fail on illegal dependencies between layers inside a module.

Postgres schema changes are Liquibase changesets, and row-level security isolates tenants.

Generated with Spring Initializr (see the root README for the dependency list).
