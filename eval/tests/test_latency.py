"""Retrieval latency with the service's default pipeline (hybrid search, re-ranking, sections) on
the real eval index: a regression past the budget fails the build."""

from atlas_eval import golden, indexing
from atlas_eval import retrieval as bench
from atlas_eval.runner import retriever_for

P95_BUDGET_MS = 800
QUESTIONS = 60


def test_p95_retrieval_stays_within_budget() -> None:
    client = indexing.build()
    try:
        retriever = retriever_for(client)
        retriever.retrieve(indexing.TENANT, "warm-up")  # load the models first
        pairs = golden.sample(golden.load(golden.GOLDEN), QUESTIONS)
        outcomes = bench.measure(pairs, retriever, indexing.TENANT)
    finally:
        client.close()
    summary = bench.summarise(outcomes)
    assert summary["p95_ms"] <= P95_BUDGET_MS, f"p95 retrieval {summary['p95_ms']} ms"
