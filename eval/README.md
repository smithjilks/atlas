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
