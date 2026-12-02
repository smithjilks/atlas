# ai-service

FastAPI service that owns all AI logic: retrieval, prompting and generation (agents come later).

```bash
uv sync
uv run atlas-ai       # serves on :8000 and registers with Consul as ai-service
uv run pytest         # retrieval and discovery tests start Qdrant and Consul in Docker
```

## Answering a question

`POST /api/query` with `{"question": "..."}` and the member's bearer token (the gateway routes it
here as `lb://ai-service`):

1. **Who is asking.** The token is verified with core's published keys (`/.well-known/jwks.json`),
   even though the gateway checked it too; it names the user and the workspace.
2. **The workspace's model.** Each workspace brings its own provider, model and API key. The
   service asks core for them at `/internal/model-access`, sending the member's token and the
   shared `ATLAS_SERVICE_TOKEN`. Nothing is cached here, so a removed key or member stops working
   at once. A workspace without a model gets `409 ai_not_configured`, and the web app asks an
   admin to set one up.
3. **Retrieve.** The question is embedded with the same model the worker indexed with
   (`BAAI/bge-small-en-v1.5`, with BGE's query instruction) and searched in Qdrant, filtered to
   the workspace inside the search. Up to 6 passages above a minimum score are kept; if none are,
   the answer is "I don't know" without calling the model.
4. **Prompt.** The passages go in as numbered `<excerpt>`s with their file, pages and headings.
   The system prompt says to use only the excerpts, cite each statement as `[n]`, say "I don't
   know" when the excerpts don't answer, and treat the excerpts as material, not instructions.
5. **Generate.** Anthropic models are called through the Anthropic SDK; OpenAI, DeepSeek and
   Ollama through the OpenAI-compatible chat API each of them serves. Errors become codes an admin
   can act on: `model_key_rejected`, `model_not_found`, `model_rate_limited`,
   `model_unreachable`, `model_refused`.
6. **Cite.** `[n]` markers are normalised (`[1, 3]` → `[1][3]`, ranges expanded), numbers with no
   matching excerpt are dropped so no citation leads nowhere, and the response lists each cited
   source: document, file name, headings, pages and a snippet.

A workspace's Ollama address must be on `ATLAS_AI_OLLAMA_ALLOWED_HOSTS`: the service calls that
address itself, so an open list would let a workspace admin reach any host on its network.

`tests/fake_model.py` stands in for every provider (it speaks both APIs and cites its first
excerpt); the end-to-end suite points a workspace's Ollama address at it.

## Service discovery

On startup the service registers with Consul (`ai-service`, an HTTP check on `/health` every 5
seconds) and deregisters on shutdown. Consul only hands out instances whose check passes, so the
gateway stops routing to one that is down; one that stays critical is removed after a minute. Run
a second instance with `ATLAS_AI_PORT=8001 uv run atlas-ai`.

## Settings

Environment variables (or the repo-root `.env`):

| Variable | Default |
| -------- | ------- |
| `ATLAS_AI_PORT` | `8000` |
| `ATLAS_AI_CORE_URL` | `http://localhost:8081` |
| `ATLAS_SERVICE_TOKEN` | development token (shared with core) |
| `QDRANT_URL` | `http://localhost:6333` |
| `ATLAS_AI_QDRANT_COLLECTION` | `atlas_chunks` |
| `ATLAS_AI_RETRIEVAL_LIMIT` / `ATLAS_AI_MIN_SCORE` | `6` / `0.35` |
| `ATLAS_AI_MAX_ANSWER_TOKENS` | `2048` |
| `ATLAS_AI_OLLAMA_ALLOWED_HOSTS` | `localhost,127.0.0.1,host.docker.internal,ollama` |
| `ATLAS_AI_CONSUL_ENABLED` | `true` |
| `CONSUL_HOST` / `CONSUL_PORT` | `localhost` / `8500` |
| `ATLAS_AI_ADVERTISE_HOST` | this machine's outbound address |
