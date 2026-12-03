"""Fine-tuning the embedding model on the generated pairs, contrastively.

The loss is MultipleNegativesRankingLoss (InfoNCE): in a batch of (query, passage) pairs, each
query's own passage is its positive and every other passage in the batch is a negative, so a
batch of 32 gives each query 31 negatives for free ("in-batch negatives"). Those are mostly easy:
passages about other topics. Hard negatives teach more: for each query, the base model's
highest-ranked passage that isn't the answer (often the same topic in another policy) is added
to the batch as an extra negative.

Only documents outside the held-out share are trained on; the held-out ones measure whether the
model learned the company's language or just memorised its passages.
"""

import hashlib
import json
import logging
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from atlas_train.evaluate import query_text
from atlas_train.pairs import Pairs

logger = logging.getLogger(__name__)

BASE_MODEL = "BAAI/bge-small-en-v1.5"
MODELS_DIR = Path(__file__).resolve().parents[3] / "models"


@dataclass(frozen=True)
class Hyperparameters:
    epochs: int = 2
    batch_size: int = 32
    learning_rate: float = 3e-5
    # A share of the steps when below 1.
    warmup_ratio: float = 0.1
    # Hard negatives per query, mined with the base model.
    hard_negatives: int = 1
    # A candidate must score this much below the query's own passage to count as a negative, so
    # an overlapping chunk that also answers the query isn't taught as wrong.
    negative_margin: float = 0.05
    seed: int = 7


def version(pairs_rows: list[Pairs], base: str, params: Hyperparameters) -> str:
    """A short digest of what the model is trained from, to name it: the same inputs give the
    same name, and new inputs never overwrite a model an index may be using."""
    digest = hashlib.sha256(f"{base}|{json.dumps(asdict(params), sort_keys=True)}".encode())
    for row in pairs_rows:
        digest.update(json.dumps([row.passage_id, row.passage, row.queries]).encode())
    return digest.hexdigest()[:8]


def train(
    rows: list[Pairs], output: Path, base: str = BASE_MODEL, params: Hyperparameters | None = None
):
    """Fine-tunes ``base`` on ``rows`` (training documents only) and saves it to ``output``."""
    from datasets import Dataset
    from sentence_transformers import (
        SentenceTransformer,
        SentenceTransformerTrainer,
        SentenceTransformerTrainingArguments,
    )
    from sentence_transformers.losses import MultipleNegativesRankingLoss
    from sentence_transformers.training_args import BatchSamplers
    from sentence_transformers.util import mine_hard_negatives

    params = params or Hyperparameters()
    random.seed(params.seed)
    model = SentenceTransformer(base, device="cpu")
    pairs = Dataset.from_dict(
        {
            "anchor": [query_text(base, q) for row in rows for q in row.queries],
            "positive": [row.passage for row in rows for _ in row.queries],
        }
    )
    passages = sorted({row.passage for row in rows})
    logger.info("%d pairs over %d passages", len(pairs), len(passages))
    dataset = mine_hard_negatives(
        pairs,
        model,
        corpus=passages,
        num_negatives=params.hard_negatives,
        relative_margin=params.negative_margin,
        sampling_strategy="top",
        output_format="n-tuple",
        batch_size=64,
        verbose=False,
    )
    logger.info("%d pairs kept a hard negative", len(dataset))
    args = SentenceTransformerTrainingArguments(
        output_dir=str(output.parent / f".{output.name}-checkpoints"),
        num_train_epochs=params.epochs,
        per_device_train_batch_size=params.batch_size,
        learning_rate=params.learning_rate,
        warmup_steps=params.warmup_ratio,
        # Two queries for the same passage in one batch would make it each other's negative.
        batch_sampler=BatchSamplers.NO_DUPLICATES,
        seed=params.seed,
        save_strategy="no",
        logging_steps=10,
        report_to="none",
        use_cpu=True,
    )
    trainer = SentenceTransformerTrainer(
        model=model,
        args=args,
        train_dataset=dataset,
        loss=MultipleNegativesRankingLoss(model),
    )
    trainer.train()
    model.save(str(output))
    return model
