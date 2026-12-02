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
3. **Retrieve** (`retrieval.py`, assembled by `build_retriever` from the settings):
   - **Hybrid search.** The question is embedded with the worker's model
     (`BAAI/bge-small-en-v1.5`, with BGE's query instruction) and encoded as BM25 terms. Qdrant
     runs both searches, each filtered to the workspace inside the search, and fuses the two
     rankings with reciprocal rank fusion. Dense search finds paraphrases; BM25 finds exact codes,
     names and figures.
   - **Knowledge graph** (off unless `ATLAS_AI_GRAPH=true` and `NEO4J_URL` are set). A question
     that names entities in the workspace's graph and asks how they relate ("who signs a
     contractor's statement of work, and how much can they approve?") is routed to the graph as
     well: the router matches the question's words against entity names (no model call), and
     fixed Cypher templates follow the relations from those entities, one hop further, and along
     paths joining two of them. The chunks reached (up to 10) join the search's candidates; the
     re-ranker decides which are kept. Simple lookups skip the graph. On the eval corpus this adds
     nothing yet: hybrid search already returns 98.3% of the passages the 30 multi-hop questions
     need, the graph returns the same, and p95 retrieval on them rises from 235 to 402 ms, so it
     is off by default.
   - **Re-ranking.** The top 20 candidates go through a cross-encoder
     (`cross-encoder/ms-marco-MiniLM-L6-v2`), which reads the question and each passage together:
     more accurate than comparing two vectors, too slow to run on everything. The best 6 are kept.
   - **Sections.** Each kept chunk is replaced by its whole section when the worker stored one
     (sections up to 1000 tokens), once per section; citations still quote the matched chunk.
   - If nothing is found, the answer is "I don't know" without calling the model.

   Every choice here was measured on the golden set with `make eval-retrieval` (free; see
   `eval/README.md`); p95 retrieval is about 230 ms there, and a test fails the build past
   800 ms.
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

`tests/fake_model.py` stands in for every provider (it speaks both APIs, streamed or not, and
cites its first excerpt); the end-to-end suite points a workspace's Ollama address at it. Add
`--token-delay 0.05` to watch an answer stream and try stopping it.

## Streaming and conversations

`POST /api/query/stream` with `{"question": "...", "conversationId": "..."}` (the id is optional)
answers the same way, as server-sent events:

```text
event: token
data: {"text":"Everyone gets "}

event: token
data: {"text":"25 days [1]."}

event: citations
data: {"answer":"Everyone gets 25 days [1].","citations":[...],"model":"...","provider":"...",
       "conversationId":"...","messageId":"..."}
```

- Everything that can be refused (sign-in, the workspace's model, the conversation, retrieval)
  happens before the first event, so those problems are ordinary problem+json responses.
- `citations` is always the last event. A model that fails part-way ends the stream with an
  `error` event carrying the same problem body instead.
- **Follow-ups.** With a `conversationId`, the service reads the conversation's last 6 messages
  from core (`/internal/conversations/{id}/history`) and has the workspace's model rewrite the
  question to stand on its own ("And contractors?" → "How much annual leave do contractors
  get?") before retrieval. A first question needs no rewrite and no extra model call.
- **History.** Each finished turn is saved in core (`/internal/conversations/turns`), which
  starts a conversation when no id is given; the final event says where. If saving fails, the
  answer still arrives, with `messageId: null`.
- **Stopping.** Answers stream from the providers through their async clients. When the asker
  disconnects, the stream is closed, which closes the request to the provider (so it stops
  generating), and the turn isn't saved.
- The time to the first token is logged with every answer.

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
| `ATLAS_AI_HISTORY_MESSAGES` | `6` |
| `ATLAS_SERVICE_TOKEN` | development token (shared with core) |
| `QDRANT_URL` | `http://localhost:6333` |
| `ATLAS_AI_QDRANT_COLLECTION` | `atlas_chunks` |
| `ATLAS_AI_RETRIEVAL_LIMIT` / `ATLAS_AI_MIN_SCORE` | `6` / `0.35` (dense similarity floor) |
| `ATLAS_AI_HYBRID` / `ATLAS_AI_SPARSE_MODEL` | `true` / `Qdrant/bm25` |
| `ATLAS_AI_RERANKER_MODEL` (empty turns re-ranking off) | `cross-encoder/ms-marco-MiniLM-L6-v2` |
| `ATLAS_AI_RERANK_CANDIDATES` / `ATLAS_AI_RERANKER_BATCH_SIZE` | `20` / `4` |
| `ATLAS_AI_RERANKER_MAX_LENGTH` / `ATLAS_AI_MIN_RELEVANCE` | `512` / `0` |
| `ATLAS_AI_EXPAND_SECTIONS` | `true` |
| `ATLAS_AI_GRAPH` / `NEO4J_URL` | `false` / empty (both needed for the graph) |
| `ATLAS_AI_GRAPH_CANDIDATES` / `ATLAS_AI_GRAPH_MAX_MENTIONS` | `10` / `12` (entities in more chunks are hubs) |
| `NEO4J_USER` / `NEO4J_PASSWORD` | `neo4j` / empty |
| `ATLAS_AI_MAX_ANSWER_TOKENS` | `2048` |
| `ATLAS_AI_OLLAMA_ALLOWED_HOSTS` | `localhost,127.0.0.1,host.docker.internal,ollama` |
| `ATLAS_AI_CONSUL_ENABLED` | `true` |
| `CONSUL_HOST` / `CONSUL_PORT` | `localhost` / `8500` |
| `ATLAS_AI_ADVERTISE_HOST` | this machine's outbound address |
