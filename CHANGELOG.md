# Changelog

All notable changes to Atlas. Versions follow [Semantic Versioning](https://semver.org/); each
version's section is its GitHub release's notes.

## [1.0.0] - 2026-12-04

The first release: a multi-tenant assistant that answers questions from a company's documents
with citations, and an agent that combines them with company data and tools.

### Accounts and workspaces
- Accounts with many workspaces each; Admin, Editor and Member roles; email invitations; a
  workspace always keeps an admin (#2–#8).
- RS256 access tokens scoped to one workspace, published as JWKS and checked by the gateway;
  rotating refresh tokens and sign-out (#4, #5, #13).
- Tenant isolation enforced by Postgres row-level security, as well as in code (#3, #8).
- Web app: sign-up, sign-in, workspace switcher, members and invitations; the token stays in an
  httpOnly cookie (#9–#14).

### Documents
- Upload to S3-compatible storage; a transactional outbox streamed to Kafka by Debezium; each
  document version processed once; failures reported, and events that can never succeed set
  aside on a dead-letter topic (#15, #17–#24).
- Docling parsing, structure-aware chunks, dense and sparse vectors in Qdrant, searchable only
  within their workspace (#19, #25, #39).
- Optional knowledge graph in Neo4j from LLM entity extraction (#40).

### Answers
- Each workspace brings its own model provider and key (Anthropic, OpenAI, DeepSeek or Ollama),
  stored encrypted (#28, #29).
- Cited answers from hybrid retrieval (BM25 + dense, fused with RRF), cross-encoder re-ranking
  and section expansion (#29, #39).
- Streaming answers with a stop button, kept conversations, and follow-up questions rewritten
  with their history (#33–#36).
- Workspace answer instructions: an admin system prompt and answer format, versioned, with
  activation and rollback, below the platform's rules (#47).

### Assistant
- A LangGraph agent with read-only SQL over sample company data, document and web search, and a
  mock Jira whose writes wait for the member's approval; the same tools over MCP (#45).

### Safety
- Guards on questions, retrieved passages and answers: injection rules and a local classifier,
  Presidio PII masking, a local NLI groundedness check, and a leak check; blocked requests are
  audited (#46).
- A red-team set of 50 prompts in the eval gate (#46).

### Cost and latency
- An answer cache that indexing retires, an optional fast model with a router, an optional
  fallback provider, per-workspace rate limits, and a usage page (#48).

### Quality
- A golden set of 234 reviewed questions and 30 multi-hop questions; RAGAS and LLM-judge scoring;
  an eval gate that runs on request against master's baseline (#37, #40).
- Embedding fine-tuning on the corpus, and blue-green reindexing with one-step rollback (#49).

### Operations
- Docker Compose for development: `make up` builds and starts everything (#1, #42).
- OpenTelemetry traces from every service to Jaeger, and model calls to a self-hosted Langfuse,
  in the optional `observability` profile (#50).
- A Helm chart with development and production values, `make k8s-up` on k3d, and a release
  workflow that pushes the images and chart to GHCR (#50).
- Images scanned with Trivy: no fixable HIGH or CRITICAL findings (#50).
- Load tested with k6: 23.6 answers per second at 60 users with no errors, after giving each
  model call four PyTorch threads and letting Consul ride out one missed health check (#51).
- A results table in the README, and a demo GIF recorded by `make demo-gif` (#51).

[1.0.0]: https://github.com/smithjilks/atlas/releases/tag/v1.0.0
