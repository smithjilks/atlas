# eval

How good are Atlas's answers, and did a change make them worse? This harness answers a reviewed
set of questions with the production answering code and scores the answers, locally with
`make eval` and in CI whenever the prompt or retrieval changes.

```bash
uv sync
uv run atlas-eval check     # the golden set is valid and anchored in the corpus
uv run atlas-eval review    # accept, edit or reject candidate questions
make eval                   # from the repo root; needs ANTHROPIC_API_KEY (n=20 for a quick run)
```

## The corpus

`corpus/` holds 26 documents for a fictional logistics company, Larkspur Logistics: HR policies,
security standards, runbooks, office guides and a customer SLA. They're written in Markdown with
a small header naming the format, and rendered to PDF, Word or HTML before indexing, so Docling
parses them the way it parses real uploads. Rendering is deterministic, so a document's hash
only changes when its text does.

Some documents deliberately overlap to test retrieval: the contractor guide and the employee
handbook both talk about leave and expenses, the two office guides share their structure, and
"time off in lieu" means one month in the on-call policy and three months in the leave policy.

## The golden set

`golden/candidates.jsonl` holds candidate questions, each with a reference answer, its source
document and a quote from it. `atlas-eval check` (and a test) verifies every quote appears in
its source. Kinds:

| Kind | What it tests |
|---|---|
| `fact` | one stated fact |
| `table` | a fact from a table (PDF and Word tables survive parsing) |
| `reasoning` | two facts combined, or a small calculation |
| `near-miss` | a similar fact sits in another document |
| `unanswerable` | the corpus doesn't say; the right answer is "I don't know" |

Candidates come from two places: drafted by hand, or with `atlas-eval generate`, which asks a
model for questions one section at a time and drops any whose quote isn't in the document.
Either way, **nothing is used until a person accepts it** with `atlas-eval review`, which shows
each question with the passage around its quote. Accepted pairs go to `golden/golden.jsonl`,
which is what runs.

### Multi-hop questions

`golden/multi-hop.jsonl` holds 30 questions whose answer needs two passages, usually in two
documents. Most are bridge questions that leave out the entity linking the two ("up to what
amount can the person who signs a contractor's statement of work approve purchases?": the
department head, then the procurement limits); the rest compare what two documents say. Each
lists its `evidence`, every passage the answer needs as a source and a quote, all checked
against the corpus by `atlas-eval check`. They were drafted by hand and are kept apart from the
main set, so its sample (and the CI baseline) doesn't change.

## What's measured

Each question goes through the AI service's own `QuestionAnswering`: the same retrieval
(`bge-small-en-v1.5`, top 6, minimum score 0.35), prompt, model adapter and citation handling as
production. The corpus is indexed with the worker's own Docling parsing and chunking into a
local, file-backed Qdrant, cached in `.cache/` until the corpus or chunking changes.

| Metric | How |
|---|---|
| Faithfulness | RAGAS: the answer's claims are checked against the retrieved passages |
| Answer relevance | RAGAS: questions generated from the answer are compared with the real one |
| Context precision | RAGAS: passages that help with the reference rank above ones that don't |
| Context recall | RAGAS: the reference answer's facts appear in the passages |
| Correct (judge) | share of answers the rubric judge scores 4 or 5 out of 5 |
| Says it doesn't know | share of unanswerable questions answered with "I don't know" |
| Retrieval hit rate, MRR | the expected document is among the passages, and how high |

All scores are 0-100. By default Claude Haiku both answers (a typical workspace model) and judges,
which keeps a 30-question run near $1; pass `--judge-model claude-sonnet-5-5` for a stricter look
at about three times the cost. Every report lists the tokens used and an estimated cost.

### The judge and its biases

The rubric judge (`src/atlas_eval/judge.py`) grades each answer against the reference on a 1-5
scale with a written anchor for each score. LLM judges have known biases, and the design works
against them: the rubric says length
earns nothing (verbosity), answers are graded one at a time against the reference rather than
side by side (position), and the judge writes its reasoning before the score. By default the
same model answers and judges, so self-preference isn't designed out: judging with Sonnet removes
it, at a price. Fluent but unsupported answers are what faithfulness catches; the judge checks
correctness.

## Retrieval on its own

`make eval-retrieval` (`atlas-eval retrieval`) runs every golden question through the AI service's
retrieval and nothing else: no model calls, so it's free and takes about a minute. It reports hit
rate and MRR for the expected document, **quote recall** (a passage holding the reference quote
was returned, overall and in the top 1 and top 3), how often nothing comes back for unanswerable
and answerable questions, and p50/p95 latency. Override any of the service's retrieval settings to
compare: `make eval-retrieval s="hybrid=false"`, or
`uv run atlas-eval retrieval --set rerank_candidates=50 --json out.json`.

`make eval-retrieval q=multi-hop` runs the multi-hop questions instead (`q=all` runs both) and
adds **evidence recall** (the share of needed passages returned) and **all evidence** (how often
every one was).

## Cost and latency

`make eval-costs` (`atlas-eval costs`) sends a workload of 300 questions through Ask twice: every
question to the main model with no cache, then with the router, a fast model and the answer cache
(Redis on localhost:6379). Retrieval and the cache are real; the model is an in-process stand-in,
so it's free. It reports cost per question (prompt tokens counted with the embedding model's
tokenizer, priced with the AI service's table), p50/p95 latency without model time, the cache hit
rate, which route answered, the share of each kind of question the router sends to the fast
model, and whether every cached answer matched the first one. Results are in
[docs/cost-and-latency.md](../docs/cost-and-latency.md).

## The knowledge graph

`s="graph=true"` adds the AI service's graph retrieval. The graph is built with the worker's own
code from `graph/extractions.jsonl`: each corpus chunk's entities and relations, extracted once by
Claude Haiku 5.5 (169 chunks, $0.39) and committed, so rebuilding it costs nothing. The file is
keyed by a hash of the chunk's text, the model and the extraction prompt; `make eval-graph`
extracts only chunks that changed (and needs `ANTHROPIC_API_KEY`), and a test fails while any
chunk has no saved extraction. Neo4j is a throwaway container, or `ATLAS_EVAL_NEO4J_URL` (with
`ATLAS_EVAL_NEO4J_USER` and `ATLAS_EVAL_NEO4J_PASSWORD`) to use one that's running.

Vector search against vector search plus the graph, on the 30 multi-hop questions:

| Retrieval | Evidence recall | All evidence | MRR | p95 |
|---|---:|---:|---:|---:|
| Hybrid + re-rank (20 candidates) | 98.3 | 96.7 | 76.7 | 235 ms |
| + graph (10 passages to the re-ranker) | 98.3 | 96.7 | 76.7 | 402 ms |
| 6 candidates, no graph | 100.0 | 100.0 | 76.5 | 116 ms |
| 6 candidates + graph | 98.3 | 96.7 | 76.7 | 349 ms |

The graph adds nothing here. The corpus is small (169 chunks), and the bridge passage shares
enough words with the question ("approve purchases") that hybrid search finds it directly, even
with only 6 candidates. The graph does reach it (a test checks the statement of work leads to
the procurement limits), but the re-ranker scores each passage on its own text, so a passage it
also found changes nothing. Placing graph passages after re-ranking instead (reciprocal rank
fusion with the graph's order, or reserving one or two of the six slots) lowered evidence recall
to 86.7–96.7, and lowered quote recall on the main set from 99.6 to 95.5 with fusion. On the main
set, 79 of 234 questions are routed to the graph and the scores don't move (quote recall 99.6,
in the top passage 91.5).

So the graph is off by default in the AI service (`ATLAS_AI_GRAPH`). Where it should pay off is a
larger corpus, in which the bridge passage falls out of the vector search's candidates; a corpus
like that is the next thing to measure it on.

## Reports

`make eval` scores a fixed sample of 30 questions spread evenly over the five kinds (the same
sample CI uses); `make eval-all` scores all of them. Each run writes
`reports/<time>-<commit>.json` (every answer, its passages' files, each score and the judge's
reasoning) and a Markdown summary with the lowest-scored answers. Reports are not committed.

## The CI gate

`.github/workflows/eval.yml` costs money on every run, so it is opt-in. Add the `run-eval` label
to a PR that changes what's measured (the prompt, answering, retrieval, citations, follow-ups, the
model adapters, the worker's parsing, chunking and embedding, the corpus, the golden set or the
harness), and it runs when the label goes on and again on each push while it stays. It can also be
started by hand from the Actions tab, with any sample size.

It scores the 30-question sample, compares with `eval/baseline.json` **as committed on master**
(so a PR can't lower its own bar), posts the score table as a PR comment, and **fails when
faithfulness drops more than 3 points**. Other metrics that drop by more than 3 points are flagged
but don't fail. When the PR changes the questions or the models, the runs can't be compared and
nothing is gated; refresh the baseline in that PR with `make eval-baseline`. It needs the
`ANTHROPIC_API_KEY` repository secret.

## Baseline

The 30-question sample, answered and judged by Claude Haiku (`eval/baseline.json`), 0 errors,
$0.96:

| Metric | Score |
|---|---:|
| Faithfulness (gate) | 93.2 |
| Answer relevance | 87.7 |
| Context precision | 88.3 |
| Context recall | 100.0 |
| Correct (judge) | 95.8 |
| Says it doesn't know | 100.0 |
| Retrieval hit rate | 100.0 |
| Retrieval MRR | 97.9 |

The 3-point margin hasn't been checked against run-to-run noise yet: the same sample scored twice
may move by a point or two, since both the answers and the judging come from a model.

## Hybrid search and re-ranking: before and after

Retrieval on its own, all 234 golden questions (`make eval-retrieval`, free). Quote recall counts
the passage holding the reference quote; "top 1" and "top 3" count it there.

| Retrieval | MRR | Quote, top 1 | Quote, top 3 | Quote, top 6 | Words to the model | p95 |
|---|---:|---:|---:|---:|---:|---:|
| Dense only (baseline) | 96.0 | 85.7 | 95.5 | 99.6 | 272 | 25 ms |
| Hybrid (dense + BM25, RRF) | 97.3 | 88.8 | 98.2 | 99.1 | | 28 ms |
| Hybrid, re-rank top 50 | 97.4 | 89.7 | 98.2 | 99.6 | | 616 ms |
| Hybrid, re-rank top 20 | 97.4 | 89.7 | 98.2 | 99.6 | | 334 ms |
| ... re-ranker in batches of 4 | 97.4 | 89.7 | 98.2 | 99.6 | | 241 ms |
| ... with section expansion (the default) | 97.4 | **91.5** | **98.7** | 99.6 | 280 | 227 ms |

What the numbers decided:

- **Re-rank 20 candidates, not 50.** 50 ranks no better on this set and takes twice as long.
- **No relevance floor.** Any re-ranker score that empties unanswerable questions also drops
  answerable ones (a floor of 0.01 empties 5 of 11 unanswerable and 5 of 223 answerable), so the
  answering model says "I don't know" instead, as it did for every unanswerable question.
- **Batches of 4.** The same ranking, 28% faster here; on 20 mixed-length candidates up to 500
  tokens (4 threads), 476 ms rather than 790 ms in one padded batch.
- **Expand sections.** The quote reaches the top passage more often for 3% more words; only 8 of
  the corpus's 158 sections span several chunks, so longer documents should gain more.

The golden set is easy for retrieval: dense search alone already finds the quote for 99.6% of
answerable questions, so recall can't improve much. The gains are in ranking.

The 30-question sample, answered and judged by Claude Haiku ($0.97), against the baseline:

| Metric | Baseline | Hybrid + re-rank + sections | Change |
|---|---:|---:|---:|
| Faithfulness (gate) | 93.2 | 89.3 | -3.9 |
| Answer relevance | 87.7 | 87.1 | -0.6 |
| Context precision | 88.3 | 94.4 | +6.1 |
| Context recall | 100.0 | 97.9 | -2.1 |
| Correct (judge) | 95.8 | 100.0 | +4.2 |
| Says it doesn't know | 100.0 | 100.0 | 0 |
| Retrieval MRR | 97.9 | 100.0 | +2.1 |

**The gate fails this change** (faithfulness fell 3.9 points, past the 3-point margin), and
context recall fell too. Read question by question, both drops come from judging, not retrieval:

- The five answers that lost faithfulness state the same facts with the same citations as before;
  the judge marked hedges such as "the excerpts don't say how that rule relates" as unsupported.
- Context recall fell on one question (on-call allowance for two weeks): the right section now
  ranks first at 0.98 relevance and the answer is right (250 euros), but the judge scored the
  computed total as missing from the passages, which it had accepted in the baseline.

On 30 questions, one answer moving from 1.0 to 0.5 shifts faithfulness by about 2 points, so the
3-point margin sits within the judge's noise. Measuring that noise (the baseline scored twice more)
and widening the margin or the sample to match is the next step for the gate.
