"""Retrieval latency with the service's default pipeline (hybrid search, re-ranking, sections) on
the real eval index: a regression past the budget fails the build.

The target is 800 ms. GitHub's runners differ in CPU from run to run (the same code measured under
800 ms on one and 870 ms on another), so CI allows 1000 ms: room for a slow runner, not for a real
regression such as re-ranking twice as slow. Each CI run writes its p95 to the job summary, so
the headroom stays visible."""

import os

from atlas_eval import golden, indexing
from atlas_eval import retrieval as bench
from atlas_eval.runner import retriever_for

P95_TARGET_MS = 800
P95_BUDGET_MS = 1000 if os.environ.get("CI") else P95_TARGET_MS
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
    p95 = bench.summarise(outcomes)["p95_ms"]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a") as out:
            out.write(
                f"Retrieval p95: **{p95} ms** over {QUESTIONS} questions "
                f"(target {P95_TARGET_MS} ms, budget {P95_BUDGET_MS} ms)\n"
            )
    assert p95 <= P95_BUDGET_MS, f"p95 retrieval {p95} ms (budget {P95_BUDGET_MS} ms)"
