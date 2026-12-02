# core

Spring Boot (MVC + JPA) service that owns Atlas's business data: users, tenants, login and
token issuing, document uploads, the transactional outbox and conversations.

## Architecture

A modular monolith (Spring Modulith) with hexagonal layers inside each module.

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
├── ai/                  each workspace's model provider, model and encrypted API key
└── shared/              small shared kernel: TenantId, base events
```

Boundaries are enforced by tests:

- `ApplicationModules.verify()` (Spring Modulith) fails on illegal dependencies between modules.
- ArchUnit rules fail on illegal dependencies between layers inside a module.

Postgres schema changes are Liquibase changesets, and row-level security isolates tenants.

## Workspace model settings

Each workspace brings its own model: an admin picks the provider (Anthropic, OpenAI, DeepSeek or a
self-hosted Ollama), the model and the workspace's API key at `PUT /api/ai-settings`.

- The key is encrypted with AES-256-GCM before it is stored, with the tenant id as authenticated
  data, so a ciphertext copied to another tenant's row can't be decrypted. The encryption key comes
  from `ATLAS_SECRETS_KEY`.
- Responses only ever show the key's last four characters (`apiKeyHint`).
- The AI service reads the decrypted settings at `GET /internal/model-access`, sending both the
  member's token and `ATLAS_SERVICE_TOKEN`. The gateway routes only `/api/**`, so this path can't be
  reached through it.

## Conversations

Questions and answers are kept as conversations so members can reopen them and ask follow-ups.

- Each conversation belongs to one member in one workspace. Row-level security checks both the
  tenant and the user, so not even a workspace admin can read another member's conversations; to
  everyone else they don't exist (404).
- The web app lists, reopens and deletes them at `/api/conversations`.
- The AI service, sending the member's token and `ATLAS_SERVICE_TOKEN`, reads a conversation's
  recent messages at `GET /internal/conversations/{id}/history` (to rewrite a follow-up into a
  standalone question) and saves each finished turn at `POST /internal/conversations/turns`, which
  starts a conversation, titled after its first question, when no id is given.
- Citations are stored as the AI service sent them (a JSON array) and returned unchanged.

Generated with Spring Initializr.
