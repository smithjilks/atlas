"""Dense retrieval on its own: recall@k and MRR for an embedding model, before fusion and
re-ranking.

The full pipeline (BM25 fused with dense search, then a cross-encoder) already ranks the right
passage first for almost every golden question, so it can't show what a better embedding model
adds. Dense search alone can: every passage of the corpus is embedded, and each question is
ranked against all of them.

- recall@k: the share of questions with a relevant passage in the top k.
- MRR: the mean of 1 / the rank of the first relevant passage (0 past rank 10).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from atlas_eval.golden import Pair
from atlas_eval.retrieval import holds_quote
from atlas_train.pairs import Pairs
from atlas_train.passages import Passage

BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "
CUTOFFS = (1, 5, 10)
MRR_DEPTH = 10


@dataclass(frozen=True)
class Query:
    text: str
    relevant: frozenset[str]


def golden_queries(
    pairs: Iterable[Pair], passages: Sequence[Passage], filenames: frozenset[str]
) -> list[Query]:
    """Answerable golden questions about these documents. A passage is relevant when it holds
    the question's reference quote."""
    queries = []
    for pair in pairs:
        if not (pair.answerable and pair.quote and pair.source in filenames):
            continue
        relevant = frozenset(
            p.id for p in passages if p.filename == pair.source and holds_quote(p.text, pair.quote)
        )
        if relevant:
            queries.append(Query(pair.question, relevant))
    return queries


def generated_queries(pairs: Iterable[Pairs], filenames: frozenset[str]) -> list[Query]:
    """Generated queries about these documents; the passage they were written for is relevant."""
    return [
        Query(query, frozenset({row.passage_id}))
        for row in pairs
        if row.filename in filenames
        for query in row.queries
    ]


def query_text(model_name: str, question: str) -> str:
    """As the AI service embeds a question: BGE models (and models tuned from one) get their
    instruction."""
    return (BGE_QUERY_INSTRUCTION if "bge" in model_name.lower() else "") + question


def measure(model, model_name: str, passages: Sequence[Passage], queries: Sequence[Query]) -> dict:
    """recall@1/5/10 and MRR, as percentages, plus the number of questions."""
    if not queries:
        return {"questions": 0}
    corpus = model.encode(
        [p.embedded for p in passages], normalize_embeddings=True, convert_to_numpy=True
    )
    asked = model.encode(
        [query_text(model_name, q.text) for q in queries],
        normalize_embeddings=True,
        convert_to_numpy=True,
    )
    ranked = np.argsort(-(asked @ corpus.T), axis=1)
    ranks = [
        _first_relevant(order, passages, q.relevant)
        for order, q in zip(ranked, queries, strict=True)
    ]
    result: dict = {"questions": len(queries)}
    for k in CUTOFFS:
        result[f"recall@{k}"] = _percent(sum(r is not None and r <= k for r in ranks), len(ranks))
    result["mrr"] = round(
        100 * sum(1 / r for r in ranks if r is not None and r <= MRR_DEPTH) / len(ranks), 1
    )
    return result


def _first_relevant(order, passages: Sequence[Passage], relevant: frozenset[str]) -> int | None:
    return next((rank for rank, i in enumerate(order, start=1) if passages[i].id in relevant), None)


def _percent(part: int, whole: int) -> float:
    return round(100 * part / whole, 1)
