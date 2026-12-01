# gateway

Spring Cloud Gateway (reactive): the single entry point for the web app.

- Validates JWTs issued by `core-api`
- Applies per-tenant rate limits (Redis)
- Routes by service name through Consul: `lb://core-api`, `lb://ai-service`
- Streams AI responses (SSE) back to the browser

It holds no business logic and no database: anything about users, tenants or documents belongs in `core-api`.

Generated with Spring Initializr (see the root README for the dependency list).
