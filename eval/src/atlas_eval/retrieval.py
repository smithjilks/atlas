"""Retrieval on its own, with no model calls: free to run, so settings can be compared on every
question in the golden set before a paid run.

For answerable questions it measures whether the expected document was found (hit rate), how high
it ranked (MRR), and whether a passage holding the reference quote was among those returned (quote
recall: a passage counts when it contains nearly all of the quote's words, since parsing a PDF or
Word file can change spacing and punctuation). For unanswerable ones it measures how often nothing
comes back. Latency is the whole retrieval call, as the service makes it.
"""

import re
import statistics
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from atlas_ai.retrieval import Passage, Retriever
from atlas_eval.golden import Pair

# The share of a quote's words a passage must contain to count as holding the quote.
QUOTE_COVERAGE = 0.9
_WORD = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Outcome:
    id: str
    kind: str
    filenames: list[str]
    hit: bool
    reciprocal_rank: float
    quote_found: bool
    # Rank of the first passage holding the quote (1-based), or None.
    quote_rank: int | None
    # Words handed to the model: what each question's context costs.
    context_words: int
    milliseconds: float
    # Multi-hop questions: how many of the passages the answer needs were returned.
    evidence_found: int = 0
    evidence_total: int = 0


def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def holds_quote(passage_text: str, quote: str) -> bool:
    wanted = words(quote)
    if not wanted:
        return False
    present = set(words(passage_text))
    return sum(w in present for w in wanted) / len(wanted) >= QUOTE_COVERAGE


def measure(pairs: Sequence[Pair], retriever: Retriever, tenant: uuid.UUID) -> list[Outcome]:
    outcomes = []
    for pair in pairs:
        started = time.perf_counter()
        passages = retriever.retrieve(tenant, pair.question)
        milliseconds = (time.perf_counter() - started) * 1000
        outcomes.append(_outcome(pair, passages, milliseconds))
    return outcomes


def _outcome(pair: Pair, passages: Sequence[Passage], milliseconds: float) -> Outcome:
    filenames = [p.filename for p in passages]
    rank = next((i for i, name in enumerate(filenames, start=1) if name == pair.source), None)
    quote_rank = next(
        (
            i
            for i, p in enumerate(passages, start=1)
            if pair.quote and holds_quote(p.text, pair.quote)
        ),
        None,
    )
    return Outcome(
        pair.id,
        pair.kind,
        filenames,
        hit=rank is not None,
        reciprocal_rank=1 / rank if rank else 0.0,
        quote_found=quote_rank is not None,
        quote_rank=quote_rank,
        context_words=sum(len(p.text.split()) for p in passages),
        milliseconds=milliseconds,
        evidence_found=sum(
            any(p.filename == e["source"] and holds_quote(p.text, e["quote"]) for p in passages)
            for e in pair.evidence
        ),
        evidence_total=len(pair.evidence),
    )


def summarise(outcomes: Sequence[Outcome]) -> dict[str, float | None]:
    answerable = [o for o in outcomes if o.kind != "unanswerable"]
    unanswerable = [o for o in outcomes if o.kind == "unanswerable"]
    times = sorted(o.milliseconds for o in outcomes)
    return {
        "hit_rate": _percent(o.hit for o in answerable),
        "mrr": _percent(o.reciprocal_rank for o in answerable),
        "quote_recall": _percent(o.quote_found for o in answerable),
        "quote_at_1": _percent(o.quote_rank == 1 for o in answerable),
        "quote_at_3": _percent(o.quote_rank is not None and o.quote_rank <= 3 for o in answerable),
        "empty_when_unanswerable": _percent(not o.filenames for o in unanswerable),
        "empty_when_answerable": _percent(not o.filenames for o in answerable),
        "context_words": round(statistics.mean(o.context_words for o in outcomes))
        if outcomes
        else None,
        "p50_ms": round(statistics.median(times), 1) if times else None,
        "p95_ms": round(percentile(times, 95), 1) if times else None,
        **_evidence([o for o in outcomes if o.evidence_total]),
    }


def _evidence(outcomes: Sequence[Outcome]) -> dict[str, float | None]:
    """For multi-hop questions: the share of needed passages returned, and how often all were."""
    if not outcomes:
        return {}
    return {
        "evidence_recall": _percent(o.evidence_found / o.evidence_total for o in outcomes),
        "all_evidence": _percent(o.evidence_found == o.evidence_total for o in outcomes),
    }


def by_kind(outcomes: Sequence[Outcome]) -> dict[str, dict[str, float | None]]:
    kinds = sorted({o.kind for o in outcomes if o.kind != "unanswerable"})
    return {
        kind: {
            "mrr": _percent(o.reciprocal_rank for o in outcomes if o.kind == kind),
            "quote_recall": _percent(o.quote_found for o in outcomes if o.kind == kind),
            **_evidence([o for o in outcomes if o.kind == kind and o.evidence_total]),
        }
        for kind in kinds
    }


def percentile(sorted_values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile of already sorted values."""
    rank = max(1, -(-len(sorted_values) * p // 100))
    return sorted_values[int(rank) - 1]


def _percent(values) -> float | None:
    values = [float(v) for v in values]
    return round(100 * sum(values) / len(values), 1) if values else None
