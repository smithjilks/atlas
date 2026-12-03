# train

Fine-tunes Atlas's embedding model (`BAAI/bge-small-en-v1.5`) on questions about the sample
corpus, and measures it against the base model on dense retrieval. Results and the reindexing
that puts a model into use are in [docs/embedding-fine-tuning.md](../docs/embedding-fine-tuning.md).

```bash
uv sync
uv run atlas-train pairs --dry-run   # what generating the pairs would cost (free)
uv run atlas-train pairs             # write data/pairs.jsonl (needs ANTHROPIC_API_KEY, ~2 cents)
uv run atlas-train finetune          # train, evaluate, write ../models/atlas-bge-small-ft-<digest>
uv run atlas-train evaluate --model ../models/atlas-bge-small-ft-<digest>
```

| Module | What it does |
|---|---|
| `passages.py` | The corpus as the worker chunks it (through the evaluation harness's index), and the held-out documents |
| `pairs.py` | Queries for each passage from Claude Haiku, with a cost estimate and a budget |
| `finetune.py` | MultipleNegativesRankingLoss with one mined hard negative per query |
| `evaluate.py` | Dense-only recall@1/5/10 and MRR over the whole corpus |
| `card.py` | The model card and the gate that decides whether an index may use the model |

`data/pairs.jsonl` is committed, so training needs no API key. When the corpus or the chunking
changes, the pairs no longer match the chunks and `finetune` says to generate them again.

Training runs on the CPU (PyTorch's CPU build, like the services) and is seeded. A model's
directory is named after a digest of its pairs and settings, so new inputs never overwrite a
model an index version may be using.
