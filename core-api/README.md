# core-api

Spring Boot (MVC + JPA) service that owns Atlas's business data: users, tenants, login and
token issuing, document uploads, the transactional outbox and conversations.

Built as a modular monolith with Spring Modulith. Each module (`identity`, `tenancy`,
`documents`, …) has its own package, and a test checks the module boundaries.
Postgres schema changes are Liquibase changesets, and row-level security isolates tenants.

Generated with Spring Initializr (see the root README for the dependency list).
