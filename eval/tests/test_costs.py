"""The free cost and latency measurement, on a small workload: the cache and the fast model cut the
cost per question without changing what's retrieved or what a cached answer says."""

import pytest
import redis as redis_lib
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import LogMessageWaitStrategy

from atlas_eval import costs, golden, indexing


@pytest.fixture(scope="module")
def redis():
    container = (
        DockerContainer("redis:8.8-alpine")
        .with_exposed_ports(6379)
        .waiting_for(LogMessageWaitStrategy("Ready to accept connections"))
    )
    with container:
        client = redis_lib.Redis(
            host=container.get_container_host_ip(), port=int(container.get_exposed_port(6379))
        )
        yield client
        client.close()


def test_the_workload_repeats_popular_questions_the_same_way_every_time():
    pairs = golden.load(golden.GOLDEN)[:30]
    first = costs.workload(pairs, 100)
    assert [p.id for p in first] == [p.id for p in costs.workload(pairs, 100)]
    assert len({p.id for p in first}) < 30  # some asked again, some never


def test_cost_per_question_falls_and_cached_answers_match(redis):
    pairs = golden.sample(golden.load(golden.GOLDEN), 20) + golden.load(golden.MULTI_HOP)[:5]
    client = indexing.build()
    try:
        report = costs.measure(pairs, client, redis, asks=60)
    finally:
        client.close()
    before, after = report["baseline"], report["optimised"]
    assert set(before["routes"]) <= {"main", "none"}
    assert after["cache_hit_rate"] > 0.3
    assert after["cost_per_query_usd"] < before["cost_per_query_usd"] / 2
    assert after["p50_ms"] < before["p50_ms"]
    assert report["cached_answers_match"]
    # Questions that need two facts or reasoning stay with the main model.
    assert report["router"]["multi-hop"] <= 0.2
