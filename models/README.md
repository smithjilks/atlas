# models

Fine-tuned embedding models, built here by `make train` (one directory per model, named after a
digest of its training data and settings) and mounted read-only at `/models` in the AI service
and the ingest worker. They aren't committed: rebuild one from `train/data/pairs.jsonl` with
`make train`.

Each directory holds the model, its `model_card.json` and a `README.md` with its evaluation.
`make reindex model=<directory>` builds an index version with it; see `docs/embedding-fine-tuning.md`.
