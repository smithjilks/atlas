# gateway

Spring Cloud Gateway (reactive): the single entry point for the web app.

- Validates JWTs issued by `core` against its published keys (`/.well-known/jwks.json`); only sign-up, sign-in and invite-link lookup are open
- Passes the verified identity on as `X-User-Id` and `X-Tenant-Id`, after removing any copies the client sent
- Applies per-tenant rate limits (Redis)
- Routes by service name through Consul: `lb://core`, `lb://ai-service`
- Streams AI responses (SSE) back to the browser

It holds no business logic and no database: anything about users, tenants or documents belongs in `core`.

Generated with Spring Initializr.
