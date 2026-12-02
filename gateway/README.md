# gateway

Spring Cloud Gateway (reactive): the single entry point for the web app.

- Validates JWTs issued by `core` against its published keys (`/.well-known/jwks.json`); only sign-up, sign-in and invite-link lookup are open
- Passes the verified identity on as `X-User-Id` and `X-Tenant-Id`, after removing any copies the client sent
- Routes by service name through Consul: `/api/query` and `/api/query/**` to `lb://ai-service`, the
  rest of `/api/**` to `lb://core`
- Limits questions per signed-in user in Redis: `ATLAS_QUERY_RATE_PER_SECOND` sustained (default 1),
  bursts of up to `ATLAS_QUERY_BURST` (default 20); over it, `429`
- Passes streamed answers (`/api/query/stream`, server-sent events) through as each event arrives.
  The gateway is reactive, so a long answer holds no thread; when the client disconnects, the
  request to the AI service is closed too, which stops the model. `StreamingAnswerTests` checks
  both.

## Service discovery

Every service registers with Consul with a health check. The gateway asks Consul only for
instances whose check passes (`query-passing`) and reuses the list for 5 seconds, so an instance
that stops or turns unhealthy stops getting requests within a few seconds. In that window a
question sent to a stopped instance is retried once on another, only when the connection itself
failed, so the question never reached the first one.

`ConsulRoutingTests` runs this against a real Consul: an instance failing its check gets no
questions, and stopping one of two healthy instances fails none.

It holds no business logic and no database: anything about users, tenants or documents belongs in `core`.

Generated with Spring Initializr.
