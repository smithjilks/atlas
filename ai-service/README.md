# ai-service

FastAPI service that owns all AI logic: retrieval, prompting, generation and the assistant (an
agent with tools, also served over MCP).

```bash
uv sync
uv run atlas-ai       # serves on :8000 and registers with Consul as ai-service
uv run pytest         # retrieval, discovery and assistant tests start Qdrant, Consul and Postgres in Docker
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
   - **Hybrid search.** The question is embedded with the model the live index version was
     built with (`BAAI/bge-small-en-v1.5` unless a [fine-tuned model](../docs/embedding-fine-tuning.md)
     was promoted; with BGE's query instruction) and encoded as BM25 terms. The `atlas_chunks`
     alias is resolved to a collection and its model together, every 5 seconds, so a question is
     never compared with vectors from another model. Qdrant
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

## The assistant

`POST /api/agent/runs` runs an agent (LangGraph, `atlas_ai/agent/`) on a request and streams what
it does as server-sent events: `run` (its id), an `activity` per tool call, then `answer` (with
citations, steps and tokens), or `approval` when it wants to change something.

- **Tools.** `search_documents` (the same retrieval as Ask, excerpts numbered across the run),
  `query_company_data` (read-only SQL), `search_web` (Tavily: the workspace's key from Settings,
  else `TAVILY_API_KEY`; not offered without either) and `create_jira_ticket` (a stand-in Jira,
  table `agent.tickets`).
- **Limits.** At most 8 model turns and 60,000 tokens a run; past either it stops and says so.
- **Approval.** Write tools pause the run (a LangGraph interrupt). The run is checkpointed in
  Postgres, so `POST /api/agent/runs/{id}/decision` (`{"approved": true|false}`) resumes it on any
  instance; only the member who started it can see or decide it.
- **SQL safety.** The query is parsed (sqlglot): one SELECT, only `company.people`,
  `leave_balances`, `expenses` and `incidents`, no `pg_*`/settings functions, no locks. It runs as
  `atlas_agent_reader` (SELECT on the company schema only, read-only transactions, 5 s timeout) with
  row-level security keyed on the workspace, and at most 50 rows come back.
- **Sample data.** `POST /api/agent/sample-data` (admins) loads a small fictional company into the
  workspace; `make seed` does it for the seeded workspaces. The schemas are migrated on startup
  (yoyo, `agent/migrations`); the roles come from `infra/postgres/init/40-agent.sh` (run
  `make agent-setup` once on a database created before it).
- **MCP.** The same tools are served at `/api/agent/mcp/` (streamable HTTP, stateless). Send the
  member's Atlas token as a bearer token; it decides the workspace. The ticket tool is marked as
  not read-only, so MCP clients ask their user before calling it.

## Workspace answer instructions

Admins can add a system prompt and an answer format for their workspace (Settings → Answer
instructions). Each save is a new version; one version, or none, is in use, and activating an
older one rolls back. Core sends the version in use with the model settings on every question, so
a change applies to the next answer. The AI service puts it after the platform's prompt, in a
`<workspace_instructions>` section that says the platform's rules win (`atlas_ai/instructions.py`);
the guardrails below run whatever it says.

## Guardrails

Every question, excerpt, web result and answer passes through `atlas_ai/guard` (all local models on
CPU, no per-request cost). See [the threat model](../docs/threat-model.md) for what each layer is
for and what it doesn't cover.

- **Questions**: injection rules, then the ProtectAI DeBERTa classifier (score ≥ 0.9). A blocked
  question gets a 422 `blocked_by_guard` and never reaches the model. Identifiers a member pastes
  (cards, bank accounts, national ids, emails, phone numbers) are masked by Presidio before the
  question goes to the workspace's provider.
- **Excerpts and web results**: the same rules, and the classifier at a stricter 0.999 (policy
  text such as "passwords must be 14 characters" reads as an instruction more often). A flagged
  one is withheld from the model; the assistant's step says how many were.
- **Answers**: financial and national ids are masked (a streamed answer flows until a word with
  a digit, then that sentence is masked whole before it's sent); an answer reciting the system
  prompt is replaced; each cited sentence is checked against its
  sources by an NLI cross-encoder, and unsupported ones are listed under the answer (flagged, not
  blocked).
- **Audit**: blocks and withholds are sent to core (`/internal/tenants/{id}/guard-events`), and
  admins see them under Settings → Blocked requests.

The eval's `test_redteam.py` gates the injection layers: ≥ 95% of the 50 attacks in
`eval/redteam/redteam.jsonl` blocked, ≤ 2% of the golden questions and corpus excerpts flagged.

## Cost and latency

What a question costs is set by which model answers it and whether a model answers at all
([results](../docs/cost-and-latency.md)):

- **Answer cache** (`atlas_ai/cache.py`): Ask keeps cited answers in Redis vector sets, one per
  workspace, settings (model, fast model, instructions version) and corpus version. A question
  within cosine 0.95 of one answered before gets that answer back, with no retrieval or model call;
  on the golden set no two different questions come that close. The ingest worker bumps the
  workspace's corpus version after indexing a document, which retires every earlier answer. Answers
  without citations, or with a sentence the grounding check couldn't support, aren't cached. If
  Redis is down, questions are answered as usual.
- **Fast model** (`atlas_ai/model_routing.py`): a workspace can add a cheaper model on the same
  provider and key. Rules send simple lookups to it; a question that sets out a situation, works
  with quantities, asks two things, reaches one fact through another, or asks for reasoning goes to
  the main model. The assistant always uses the main model (it needs its tool use); rewriting a
  follow-up uses the fast one.
- **Fallback provider**: when the chosen model is rate limited, unreachable or fails, the answer
  comes from the workspace's fallback provider instead. A rejected key, unknown model or refusal
  doesn't fall back (it would fail there too, or hide a setting to fix). A stream falls back only
  before its first word.
- **Usage**: every answer is recorded in core (`/internal/tenants/{id}/usage`): Ask or assistant,
  which route answered (main, fast, fallback, cache), tokens in and out, estimated cost and time.
  Prices are list prices per million tokens in `atlas_ai/pricing.py`; a model without a published
  price records no cost, and `ATLAS_AI_MODEL_PRICES` adds or overrides prices. Admins see the
  totals on the Usage page.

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
| `ATLAS_AI_QDRANT_COLLECTION` | `atlas_chunks` (the live version's alias) |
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
| `ATLAS_AI_AGENT` | `true` (the assistant and its endpoints) |
| `POSTGRES_HOST` / `POSTGRES_PORT` / `POSTGRES_DB` | `localhost` / `5432` / `atlas` |
| `POSTGRES_AGENT_USER` / `POSTGRES_AGENT_PASSWORD` | `atlas_agent` / empty |
| `POSTGRES_AGENT_READER_USER` / `POSTGRES_AGENT_READER_PASSWORD` | `atlas_agent_reader` / empty |
| `ATLAS_AI_AGENT_MAX_STEPS` / `ATLAS_AI_AGENT_TOKEN_BUDGET` / `ATLAS_AI_AGENT_MAX_ROWS` | `8` / `60000` / `50` |
| `TAVILY_API_KEY` | empty (web search only with a workspace's own key) |
| `ATLAS_AI_GUARD` | `true` (all guardrails) |
| `ATLAS_AI_GUARD_INJECTION_MODEL` (empty: rules only) | `protectai/deberta-v3-base-prompt-injection-v2` |
| `ATLAS_AI_GUARD_INJECTION_THRESHOLD` / `ATLAS_AI_GUARD_EXCERPT_INJECTION_THRESHOLD` | `0.9` / `0.999` |
| `ATLAS_AI_GUARD_NLI_MODEL` (empty: no grounding check) / `ATLAS_AI_GUARD_GROUNDING_THRESHOLD` | `cross-encoder/nli-deberta-v3-xsmall` / `0.5` |
| `ATLAS_AI_GUARD_PII` | `true` (Presidio masking) |
| `REDIS_HOST` / `REDIS_PORT` | `localhost` / `6379` |
| `ATLAS_AI_ANSWER_CACHE` / `ATLAS_AI_ANSWER_CACHE_THRESHOLD` / `ATLAS_AI_ANSWER_CACHE_TTL_SECONDS` | `true` / `0.95` / `86400` |
| `ATLAS_AI_MODEL_ROUTER` | `true` (simple questions to a workspace's fast model, if it has one) |
| `ATLAS_AI_MODEL_PRICES` | empty; JSON `{"model": [input, output]}` in USD per million tokens |
| `ATLAS_AI_CONSUL_ENABLED` | `true` |
| `CONSUL_HOST` / `CONSUL_PORT` | `localhost` / `8500` |
| `ATLAS_AI_ADVERTISE_HOST` | this machine's outbound address |
