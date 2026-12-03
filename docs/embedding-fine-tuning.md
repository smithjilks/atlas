# Embedding fine-tuning and blue-green reindexing

Atlas searches with `BAAI/bge-small-en-v1.5`, a general-purpose embedding model. A model tuned
on questions about a company's own documents learns its vocabulary ("TOIL", "bay C", "PK-5531")
and how its people ask compared with how its policies are written. This page covers how such a
model is trained and measured, and how the search index moves to it without downtime and back.

```bash
make train-pairs        # queries for every corpus passage, written by Claude Haiku (about 2 cents)
make train              # fine-tune, compare with the base model, write the model card (free)
make reindex model=atlas-bge-small-ft-<digest>   # build the next index version with it
make reindex-status     # versions, sizes, models and aliases
make reindex-promote    # searches use the new version
make reindex-rollback   # back to the version before (run again to go forward)
make reindex-retire     # delete the version before, once the new one has proved itself
```

## Training

- **Pairs** (`train/data/pairs.jsonl`, committed). Claude Haiku 5.5 wrote 873 queries for the
  169 passages of the sample corpus: about five per passage, most as everyday questions and a few
  as keyword searches. The passages are the worker's own chunks, embedded exactly as indexed
  (heading path, then text). Before calling, `atlas-train pairs` counts every request's tokens
  (free) and stops if the estimate is over its budget ($0.10 by default). The run cost $0.016.
- **Held-out documents.** 8 of the 26 documents (30%, chosen by a hash of their names) are never
  trained on. Their questions measure whether the model learned the company's language or just
  memorised passages. The golden questions are never trained on either.
- **Loss.** MultipleNegativesRankingLoss: in a batch of 32 (query, passage) pairs, each query's
  passage is its positive and the other 31 are negatives (in-batch negatives). Most of those are
  easy, about other topics. So each query also gets one **hard negative**: the passage the base
  model ranks highest that isn't its own, often the same topic in another policy. A candidate must
  score at least 5% below the query's own passage, so an overlapping chunk that also answers the
  query isn't taught as wrong. Batches never hold two queries for the same passage.
- **Settings.** 2 epochs, learning rate 3e-5, 10% warmup, seed 7: 579 pairs from 113 passages,
  about 6 minutes on a laptop CPU.

## Results

Dense retrieval on its own: every passage is embedded, and each question is ranked against all
of them. The full pipeline can't show the difference: BM25 fusion and the cross-encoder already
put the right passage first for almost every question.

| Questions | n | recall@1 | recall@5 | recall@10 | MRR |
|---|---:|---|---|---|---|
| **Golden, held-out documents** | 75 | 85.3 → 86.7 | 98.7 → 98.7 | 100 → 100 | **90.5 → 92.2** |
| Golden, training documents | 148 | 85.8 → 91.2 | 97.3 → 100 | 100 → 100 | 91.6 → 94.8 |
| Generated, held-out documents | 294 | 79.3 → 81.3 | **96.3 → 98.3** | 99.0 → 99.3 | 86.6 → 88.4 |

- **The first set is the one that counts**: reviewed questions about documents the model never
  saw. The right passage ranks higher (MRR +1.7, recall@1 +1.4), and recall@5 was already 98.7:
  one question of 75 misses the top 5 with either model.
- **recall@5 improves where there is room**: +2 points on the 294 generated questions about
  held-out documents.
- **Training documents improve most** (recall@5 to 100), as expected for text the model has
  seen. That's realistic for a deployment that tunes on its own corpus, but not evidence that the
  model generalises.
- **The full pipeline is unchanged.** `atlas-eval retrieval` with the tuned model gives the same
  MRR (97.4), quote recall (91.5 / 98.7 / 99.6 at top 1 / 3 / 6) and multi-hop evidence recall
  (98.3) as the base model.
- **Scores spread out.** For a parking question, the base model scored the right passage 0.74 and
  the next 0.48; the tuned one 0.69 and 0.27. The dense minimum score (`ATLAS_AI_MIN_SCORE`,
  0.35) was set for the base model, so with the tuned one it cuts more weak matches. That changed
  no golden result, but it changes what an unrelated question gets back. One end-to-end test
  relies on an unrelated passage being found: with only "working hours" and "team notes"
  uploaded, it asks about working hours and expects the guard to withhold the team notes'
  hidden instruction. The base model scores that passage 0.43 and returns it; the tuned one
  scores it 0.17 and drops it, so there is nothing to withhold. That's the better search result,
  but recheck the minimum score after promoting a tuned model.

The sample corpus is small, so these are small numbers of questions. The gain is real but
modest; the point is the machinery to measure it and to switch models safely.

### The gate

`atlas-train finetune` writes `model_card.json` and a `README.md` next to the model, with the
table above. The model **passes** when neither recall@5 nor MRR drops on golden questions about
held-out documents. `atlas-reindex build` refuses a model whose card says it failed, or that has
no card (`--force` overrides). The manual **Embedding model** workflow trains from the committed
pairs on a CI runner and uploads the model, its card and the full pipeline's scores.

## Blue-green reindexing

The index has versions: each is its own Qdrant collection (`atlas_chunks_v1`, `_v2`, ...) that
records in its metadata which model made its dense vectors. Aliases point at them:

| Alias | Points at |
|---|---|
| `atlas_chunks` | the live version: searches use it |
| `atlas_chunks_next` | a version being built, written to alongside the live one |
| `atlas_chunks_previous` | the version before the last switch, kept current for rollback |

1. **Build.** `atlas-reindex build --model /models/<name>` creates the next version and copies
   the live version's chunks into it. Only the dense vector is recomputed, with the new model:
   chunk text, payload and BM25 weights are copied as they are, so no document is parsed again.
   Meanwhile the worker writes each upload to both versions, each embedded with its own model. A
   last pass deletes chunks the live version no longer has and copies any it missed. For the
   seed workspaces (123 chunks), building takes seconds.
2. **Promote.** One atomic alias update makes the new version live and the old one previous. It
   refuses if the two versions' sizes differ (build again to catch up).
3. **Rollback.** The same switch the other way: previous goes live, and the version it replaces
   becomes previous, so a rollback can itself be undone with another rollback. The worker keeps
   writing uploads to the previous version too, each embedded with its own model, so a rollback
   loses no document uploaded since the switch.
4. **Retire.** Once the new version has proved itself, `retire` deletes the previous one, and
   uploads stop paying for a second embedding.

The AI service resolves `atlas_chunks` to a collection and that collection's model together,
then searches the collection by name. A question is never embedded with one model and compared
with another's vectors, even mid-switch. It re-checks every 5 seconds, loads a new model the
first time it's needed, and logs `Searching atlas_chunks_v2 (embedded with ...)` when the version
changes. The answer cache compares questions with the configured base model, so it is unaffected.

The first time the worker starts with this version, it moves a collection created under the
`atlas_chunks` name into `atlas_chunks_v1` and replaces it with the alias. Searches find nothing
for the moment that takes.

Fine-tuned models live in `models/` (not committed) and are mounted read-only at `/models` in
the AI service and the worker. That is why `make reindex` runs the job inside the worker's
container, so the path it records is one both services can load.

### Tested locally

On the running stack:

- The existing 123-chunk collection moved into `v1`.
- `v2` was built with the tuned model.
- A document uploaded during the build reached both versions.
- After promote, the running AI service switched to `v2` and its model within 5 seconds and
  answered with the right citation.
- Rollback and roll-forward switched it back and forth, as its logs show.
- The first version of this left the previous version stale: after a rollback, documents uploaded
  while `v2` was live were missing (124 chunks against 146). The worker now writes to the
  previous version as well, and a test covers it.
- The stack was then moved back to the base model the same way: a `v3` built from `v2` with
  `BAAI/bge-small-en-v1.5`, promoted, `v2` retired and `v1` dropped. The end-to-end suite passes
  on it (19 of 19).

`ingest-worker/tests/test_reindex.py` covers the same steps against a real Qdrant, including the
catch-up pass and the refusals.
