"""What the fast model, the router and the answer cache save, measured for free.

The same workload of questions goes through Ask twice:
- baseline: every question to the main model, no cache;
- optimised: simple questions to the fast model (the router), repeats from the Redis cache.

Retrieval and the cache are the real ones, on the eval's index; the model is an in-process
stand-in, so nothing is billed. Its token counts are what a real model would be sent: the system
prompt, the question and the retrieved excerpts, counted with the embedding model's tokenizer (an
approximation of a provider's own count) and priced with the AI service's table. Answers are a
fixed length (ANSWER_WORDS), so both runs pay the same output.

Latency is the system's own: settings, cache lookup, retrieval and re-ranking, citing. The stand-in
answers instantly, so model time is left out: it would add the same to both runs on a miss and
nothing to a cache hit.

The workload repeats questions the way a workspace does (a few asked often, most rarely): asks are
drawn with Zipf weights from the golden and multi-hop questions, with a fixed seed.
"""

import random
import time
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from qdrant_client import QdrantClient

from atlas_ai.answering import QuestionAnswering
from atlas_ai.auth import Caller
from atlas_ai.cache import CORPUS_VERSION_KEY, RedisAnswerCache
from atlas_ai.model_access import ModelAccess, Provider
from atlas_ai.model_routing import ModelRouter
from atlas_ai.models import Completion
from atlas_ai.retrieval import QueryEmbedder, build_retriever
from atlas_ai.usage import Usage
from atlas_eval import indexing
from atlas_eval.golden import Pair
from atlas_eval.retrieval import percentile
from atlas_eval.runner import retrieval_settings

MAIN_MODEL = "claude-sonnet-5-5"
FAST_MODEL = "claude-haiku-5-5"
ANSWER_WORDS = 60


class TokenCounter:
    def __init__(self, embedder: QueryEmbedder) -> None:
        self._tokenizer = embedder._model.tokenizer

    def count(self, text: str) -> int:
        return len(self._tokenizer(text, add_special_tokens=False)["input_ids"])


class StandIn:
    """Answers at once, citing the first excerpt, and reports the tokens it was sent."""

    def __init__(self, model: str, tokens: TokenCounter) -> None:
        self._model, self._tokens = model, tokens

    def complete(self, system, messages) -> Completion:
        text = "According to the documents " + " ".join(["detail"] * ANSWER_WORDS) + " [1]."
        sent = system + "".join(m.content for m in messages)
        return Completion(text, self._model, self._tokens.count(sent), self._tokens.count(text))


class StandIns:
    def __init__(self, tokens: TokenCounter) -> None:
        self._tokens = tokens

    def for_workspace(self, access: ModelAccess) -> StandIn:
        return StandIn(access.model, self._tokens)


class Usages:
    def __init__(self) -> None:
        self.records: list[Usage] = []

    def record(self, usage: Usage) -> None:
        self.records.append(usage)


class Settings:
    def __init__(self, access: ModelAccess) -> None:
        self._access = access

    def for_caller(self, token: str) -> ModelAccess:
        return self._access


@dataclass
class Ask:
    question: str
    kind: str
    route: str  # main | fast | cache | none (nothing retrieved: no model call)
    cost_usd: float
    latency_ms: float
    text: str


@dataclass
class Run:
    asks: list[Ask] = field(default_factory=list)

    def summary(self) -> dict:
        latencies = sorted(a.latency_ms for a in self.asks)
        cost = sum(a.cost_usd for a in self.asks)
        routes = Counter(a.route for a in self.asks)
        return {
            "asks": len(self.asks),
            "cost_usd": round(cost, 6),
            "cost_per_query_usd": round(cost / len(self.asks), 6),
            "p50_ms": round(percentile(latencies, 50)),
            "p95_ms": round(percentile(latencies, 95)),
            "cache_hit_rate": round(routes["cache"] / len(self.asks), 3),
            "routes": dict(sorted(routes.items())),
        }


def workload(pairs: Sequence[Pair], asks: int, seed: int = 7) -> list[Pair]:
    """asks questions drawn from pairs with Zipf weights (the first few asked most), shuffled the
    same way every time."""
    order = list(pairs)
    random.Random(seed).shuffle(order)
    weights = [1 / (rank + 1) for rank in range(len(order))]
    return random.Random(seed + 1).choices(order, weights=weights, k=asks)


def measure(
    pairs: Sequence[Pair], client: QdrantClient, redis, asks: int = 200, seed: int = 7
) -> dict:
    settings = retrieval_settings()
    embedder = QueryEmbedder(settings.embedding_model)
    retriever = build_retriever(settings, client, None, embedder)
    tokens = TokenCounter(embedder)
    retriever.retrieve(indexing.TENANT, "warm-up")  # load the models before timing
    asked = workload(pairs, asks, seed)

    baseline = ModelAccess(Provider.ANTHROPIC, MAIN_MODEL, None, "unused")
    optimised = ModelAccess(Provider.ANTHROPIC, MAIN_MODEL, None, "unused", fast_model=FAST_MODEL)
    # Start cold: retire anything an earlier run cached, as indexing a document does.
    redis.incr(CORPUS_VERSION_KEY.format(tenant_id=indexing.TENANT))
    before, after = Usages(), Usages()
    plain = QuestionAnswering(Settings(baseline), retriever, StandIns(tokens), usage=before)
    tuned = QuestionAnswering(
        Settings(optimised),
        retriever,
        StandIns(tokens),
        router=ModelRouter(),
        cache=RedisAnswerCache(redis, embedder),
        usage=after,
    )
    runs = {"baseline": _run(asked, plain, before), "optimised": _run(asked, tuned, after)}
    return {
        "workload": {"asks": len(asked), "distinct_questions": len({p.id for p in asked})},
        "models": {"main": MAIN_MODEL, "fast": FAST_MODEL},
        "baseline": runs["baseline"].summary(),
        "optimised": runs["optimised"].summary(),
        "router": _router_by_kind(pairs),
        "cached_answers_match": _cached_answers_match(runs["optimised"]),
    }


def _run(asked: Sequence[Pair], answering: QuestionAnswering, usages: Usages) -> Run:
    caller = Caller(uuid.uuid4(), indexing.TENANT, "eval")
    run = Run()
    for pair in asked:
        before = len(usages.records)
        started = time.perf_counter()
        answer = answering.answer(caller, pair.question)
        latency = (time.perf_counter() - started) * 1000
        record = usages.records[before] if len(usages.records) > before else None
        run.asks.append(
            Ask(
                pair.question,
                pair.kind,
                record.route if record else "none",
                float(record.cost_usd or 0) if record else 0.0,
                latency,
                answer.text,
            )
        )
    return run


def _router_by_kind(pairs: Sequence[Pair]) -> dict[str, float]:
    """The share of each kind of question the router sends to the fast model."""
    router = ModelRouter()
    by_kind: dict[str, list[bool]] = {}
    for pair in pairs:
        by_kind.setdefault(pair.kind, []).append(router.route(pair.question) == "fast")
    return {kind: round(sum(v) / len(v), 2) for kind, v in sorted(by_kind.items())}


def _cached_answers_match(run: Run) -> bool:
    """Every answer from the cache is the one first given to that question."""
    first: dict[str, str] = {}
    for ask in run.asks:
        if ask.route == "cache" and first.get(ask.question) != ask.text:
            return False
        first.setdefault(ask.question, ask.text)
    return True
