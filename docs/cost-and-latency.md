# Cost and latency

What a question costs depends on which model answers it, and whether any model does. Atlas has
three levers, each optional per workspace or deployment:

- **The answer cache.** A question asked again gets the earlier answer from Redis: no retrieval,
  no model call. Indexing a document retires the workspace's cached answers.
- **A fast model.** Admins can add a cheaper model on the same provider and key. Rules send simple
  lookups to it; anything that needs reasoning goes to the main model.
- **A fallback provider.** This is for reliability rather than cost: when the main provider is
  down or rate limiting, another one answers.

Admins see what answers cost on the Usage page: per day and per model, the route that answered,
tokens, estimated cost, and median and p95 time to answer.

## Results

Measured with `make eval-costs`, at no cost. The workload is 300 asks drawn from the golden and
multi-hop questions with Zipf weights, as in a real workspace where a few questions are asked
often and most rarely. That gives 119 distinct questions. The workload runs twice: first with
every question going to the main model and no cache, then with the router, a fast model and the
cache.

| | Main model only | Cache + fast model | Change |
|---|---:|---:|---:|
| Cost per question | $0.00211 | $0.00038 | **−82%** |
| Answered from the cache | 0% | 60% | |
| Answered by the fast model | 0 | 70 of 300 | |
| Answered by the main model | 300 | 49 of 300 | |
| Time to answer, median | 168 ms | 16 ms | **−90%** |
| Time to answer, p95 | 234 ms | 238 ms | unchanged |

The cost assumes Claude Sonnet 5.5 as the main model ($2 / $10 per million input / output tokens)
and Claude Haiku 5.5 as the fast one ($0.10 / $0.50), at list prices. Without a fast model, the
cache alone brings the cost per question down by the cache hit rate (60% here).

**Quality is unchanged where it can be measured for free:**

- **Retrieval is identical.** The levers don't change what is retrieved. `make eval-retrieval`
  gives the same MRR (97.4) and quote recall (91.5 / 98.7 / 99.6 at top 1 / 3 / 6) as before.
- **Every cached answer was word for word the first answer to that question.** Only cited answers
  whose cited sentences all passed the grounding check are cached.
- **The router keeps hard questions on the main model.** It sends 8% of reasoning questions and
  7% of multi-hop questions to the fast model. It sends 72% of plain facts and 59% of table
  lookups.

**What this doesn't show:**

- **Model time.** The stand-in answers instantly, so the times above are Atlas's own work:
  settings, the cache lookup, retrieval with re-ranking, and citing. A real model adds seconds to
  every miss and nothing to a cache hit. A fast model usually adds fewer seconds. So the median
  falls further with a real model, while p95 is still a miss and falls only as far as the fast
  model is quicker.
- **Fast-model answer quality.** How much worse a smaller model answers the simple questions it
  gets needs a paid eval run (`make eval` with `answer_model` set to the fast model). It hasn't
  been run.
- **Token counts are estimated.** Prompts are counted with the embedding model's tokenizer, not
  the provider's, and every answer is 60 words. Both runs share these assumptions, so the
  comparison holds even though the absolute dollars are approximate. In production, usage records
  hold the provider's own counts.
- **Repeat rate.** The cache hit rate depends on how often a workspace's questions repeat, word
  for word or nearly (cosine ≥ 0.95). Paraphrases further apart than that, such as "How much
  leave do I get?" and "How many days of annual leave am I entitled to?" (0.84), are misses.

## Load

`make load-test` runs a k6 test of Ask through the gateway. The manual `Load test` workflow runs
it on the whole stack in CI. A local run had 10 virtual users for 30 s against the stand-in model
(with a 50 ms delay per token). All requests came from one user, so the per-user limit throttled
64%. Of the 50 answers, none failed, and the median was 143 ms (mostly cache hits). The
per-workspace limit is tested in the gateway's tests: members of one workspace share a single
bucket.

To load the services rather than the limits, the limits were raised (`ATLAS_QUERY_*` and
`ATLAS_WORKSPACE_QUERY_*` at 1000) for these runs. They used Docker Compose on one laptop (24
cores), the stand-in model, the seeded Northwind Traders workspace and the test's 12 questions,
each user pausing 1–3 s between questions:

| Users | Answers per second | Median | p95 | Errors |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 9.3 | 71 ms | 142 ms | 0 |
| 60 | 23.6 | 358 ms | 1.03 s | 0 |

The AI service is the bottleneck: at 60 users it used about 8 cores while the gateway and core
used under one each. Every question runs the injection classifier and is embedded for the cache
lookup, even when the answer is cached. Two changes came from these runs:

- **Four PyTorch threads per model call** (`OMP_NUM_THREADS=4` in the image). Model calls run
  side by side on the request thread pool, and each used every core, so they competed. At 60
  users, the median fell from 0.80 s to 0.46 s and p95 from 1.94 s to 1.21 s. One thread and
  eight were both slower than four.
- **One missed health check is tolerated.** A 60-user burst right after a restart held up
  `/health` past its 2 s deadline once. Consul then marked the only instance critical, and the
  gateway answered "no servers" for about 3 seconds (4–6% of a one-minute run). Consul now marks
  an instance critical after two failed checks.

What this doesn't show: a real model adds seconds to every answer that isn't cached, and the
first requests after a JVM starts are slow. Right after the stack starts, the first answers took
up to 14 s while the gateway and core warmed up.

## How it works

- **The cache** lives in Redis 8 vector sets. There is one set per workspace, settings (main
  model, fast model, instructions version) and corpus version, so an answer is reused only for
  the setup that produced it. The ingest worker increments `atlas:corpus:{tenant}` after it
  indexes a document; earlier sets become unreachable and expire within a day. Questions pass the
  input guard before the lookup. A follow-up is rewritten into a standalone question before the
  lookup. If Redis is down, answers carry on without the cache.
- **The router** (`atlas_ai/model_routing.py`) uses rules, not a model. A question goes to the
  main model if it:
  - is long;
  - asks two things;
  - sets out a situation ("I work four days a week. …");
  - contains quantities;
  - reaches a fact through another ("the person who …");
  - asks for reasoning, a comparison or a list.

  The assistant always uses the main model.
- **The fallback** applies when the provider rate limits, is unreachable or fails. A rejected key,
  an unknown model or a refusal doesn't fall back. A streamed answer falls back only before its
  first word.
- **Rate limits** at the gateway apply per user (`ATLAS_QUERY_RATE_PER_SECOND`, `ATLAS_QUERY_BURST`)
  and per workspace (`ATLAS_WORKSPACE_QUERY_RATE_PER_SECOND`, default 5; `ATLAS_WORKSPACE_QUERY_BURST`,
  default 100).
- **Local models**: the `local-llm` compose profile runs Ollama. A workspace that chooses it pays
  nothing per token.
