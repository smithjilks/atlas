"""Runs the golden set through the real answering code and scores every answer.

1. Index the corpus with the worker's code (cached between runs).
2. Answer each question with the AI service's QuestionAnswering: the same retrieval, prompt,
   model adapter and citation handling as production, with the workspace's model set to
   ``answer_model``.
3. Score each answer: RAGAS faithfulness, answer relevancy, context precision and context recall
   (judged by ``judge_model``), the rubric judge's correctness, and retrieval hit rate and
   reciprocal rank (no model needed: was the expected document retrieved, and how high?).

Questions with no answer in the corpus are scored only on whether the assistant said so.
"""

import asyncio
import contextlib
import logging
import math
import threading
import time
import uuid
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

from neo4j import Driver, GraphDatabase
from qdrant_client import QdrantClient

from atlas_ai.answering import QuestionAnswering
from atlas_ai.auth import Caller
from atlas_ai.config import Settings
from atlas_ai.model_access import ModelAccess, Provider
from atlas_ai.models import Completion, ModelFactory
from atlas_ai.retrieval import Passage, Retriever, build_retriever
from atlas_eval import graph as eval_graph
from atlas_eval import indexing
from atlas_eval.golden import Pair
from atlas_eval.judge import Judge
from atlas_eval.usage import UsageMeter

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"
ABSTENTION = ("i don't know", "i do not know", "couldn't find", "could not find")


@dataclass
class RunConfig:
    api_key: str
    answer_model: str = "claude-haiku-5-5"
    # Another provider answers instead (tests use the stand-in model through "ollama").
    provider: Provider = Provider.ANTHROPIC
    base_url: str | None = None
    judge_model: str = "claude-haiku-5-5"
    # Overrides of the AI service's retrieval settings (hybrid, retrieval_limit, ...); the rest
    # are the service's defaults, so the eval measures what the service runs.
    retrieval: dict[str, Any] = field(default_factory=dict)
    max_answer_tokens: int = 2048
    concurrency: int = 4


@dataclass
class Result:
    id: str
    kind: str
    question: str
    reference: str
    source: str | None
    answer: str = ""
    citations: int = 0
    retrieved: list[str] = field(default_factory=list)  # file names, best first
    error: str | None = None
    scores: dict[str, float | None] = field(default_factory=dict)
    judge_reasoning: str | None = None
    abstained: bool | None = None


class _StaticSettings:
    def __init__(self, access: ModelAccess) -> None:
        self._access = access

    def for_caller(self, token: str) -> ModelAccess:
        return self._access


# The settings that decide what's retrieved, recorded in each report.
RETRIEVAL_SETTINGS = (
    "embedding_model",
    "hybrid",
    "sparse_model",
    "retrieval_limit",
    "min_score",
    "reranker_model",
    "rerank_candidates",
    "reranker_max_length",
    "reranker_batch_size",
    "min_relevance",
    "expand_sections",
    "graph",
    "graph_candidates",
    "graph_max_mentions",
)


def retrieval_settings(overrides: dict[str, Any] | None = None) -> Settings:
    return Settings(qdrant_collection=indexing.COLLECTION, **(overrides or {}))


def retriever_for(
    client: QdrantClient, overrides: dict[str, Any] | None = None, graph: Driver | None = None
) -> Retriever:
    """The service's retrieval pipeline over the eval's local index (and, given a driver, the
    corpus's knowledge graph)."""
    return build_retriever(retrieval_settings(overrides), client, graph)


@contextlib.contextmanager
def graph_for(client: QdrantClient, overrides: dict[str, Any] | None) -> Iterator[Driver | None]:
    """A driver for a Neo4j holding the corpus's graph when the settings turn the graph on."""
    if not retrieval_settings(overrides).graph:
        yield None
        return
    with eval_graph.loaded(client) as (url, auth):
        driver = GraphDatabase.driver(url, auth=auth)
        try:
            yield driver
        finally:
            driver.close()


class _RecordingRetriever:
    """Keeps what was retrieved for each question, for the context metrics."""

    def __init__(self, inner: Retriever) -> None:
        self._inner = inner
        self._lock = threading.Lock()
        self.passages: dict[str, list[Passage]] = {}

    def retrieve(self, tenant_id: uuid.UUID, question: str) -> list[Passage]:
        passages = self._inner.retrieve(tenant_id, question)
        with self._lock:
            self.passages[question] = passages
        return passages


class _MeteredFactory:
    def __init__(self, inner: ModelFactory, meter: UsageMeter) -> None:
        self._inner, self._meter = inner, meter

    def for_workspace(self, access: ModelAccess):
        model, meter = self._inner.for_workspace(access), self._meter

        class Metered:
            def complete(self, system, messages) -> Completion:
                completion = model.complete(system, messages)
                meter.add(completion.model, completion.input_tokens, completion.output_tokens)
                return completion

            def stream(self, system, messages):
                return model.stream(system, messages)

        return Metered()


def answer_all(pairs: Sequence[Pair], config: RunConfig, meter: UsageMeter) -> list[Result]:
    client = indexing.build()
    stack = contextlib.ExitStack()
    graph = stack.enter_context(graph_for(client, config.retrieval))
    retriever = _RecordingRetriever(retriever_for(client, config.retrieval, graph))
    access = ModelAccess(config.provider, config.answer_model, config.base_url, config.api_key)
    answering = QuestionAnswering(
        _StaticSettings(access),
        retriever,
        _MeteredFactory(
            ModelFactory(config.max_answer_tokens, 120, frozenset({"127.0.0.1", "localhost"})),
            meter,
        ),
    )
    caller = Caller(uuid.uuid4(), indexing.TENANT, "eval")

    def one(pair: Pair) -> Result:
        result = Result(pair.id, pair.kind, pair.question, pair.reference, pair.source)
        try:
            answer = answering.answer(caller, pair.question)
            result.answer, result.citations = answer.text, len(answer.citations)
        except Exception as error:  # a failed question is reported, not fatal
            # The service's errors are written for members; the provider's own message says why.
            cause = f" ({error.__cause__})" if error.__cause__ else ""
            logger.warning("%s failed: %s%s", pair.id, error, cause)
            result.error = f"{type(error).__name__}: {error}{cause}"
        passages = retriever.passages.get(pair.question, [])
        result.retrieved = [p.filename for p in passages]
        result._contexts = [p.text for p in passages]  # type: ignore[attr-defined]
        return result

    try:
        with ThreadPoolExecutor(config.concurrency) as pool:
            return list(pool.map(one, pairs))
    finally:
        stack.close()
        client.close()


async def score_all(results: list[Result], config: RunConfig, meter: UsageMeter) -> None:
    from anthropic import AsyncAnthropic
    from ragas.embeddings.huggingface_provider import HuggingFaceEmbeddings
    from ragas.llms.base import llm_factory
    from ragas.metrics.collections import (
        AnswerRelevancy,
        ContextPrecisionWithReference,
        ContextRecall,
        Faithfulness,
    )

    client = meter.meter_anthropic(AsyncAnthropic(api_key=config.api_key, max_retries=6))
    llm = llm_factory(config.judge_model, provider="anthropic", client=client, max_tokens=4096)
    embeddings = HuggingFaceEmbeddings(model=EMBEDDING_MODEL)
    faithfulness = Faithfulness(llm=llm)
    relevancy = AnswerRelevancy(llm=llm, embeddings=embeddings)
    precision = ContextPrecisionWithReference(llm=llm)
    recall = ContextRecall(llm=llm)
    judge = Judge(AsyncAnthropic(api_key=config.api_key, max_retries=6), config.judge_model, meter)
    limit = asyncio.Semaphore(config.concurrency)

    async def metric(name: str, result: Result, call) -> None:
        try:
            value = (await call).value
            result.scores[name] = None if value is None or math.isnan(value) else float(value)
        except Exception as error:
            logger.warning("%s: %s failed: %s", result.id, name, error)
            result.scores[name] = None

    async def one(result: Result) -> None:
        async with limit:
            contexts: list[str] = getattr(result, "_contexts", [])
            if result.error is None:
                try:
                    verdict = await judge.grade(result.question, result.reference, result.answer)
                    result.scores["correctness"] = float(verdict.score)
                    result.judge_reasoning, result.abstained = verdict.reasoning, verdict.abstained
                except Exception as error:
                    logger.warning("%s: judge failed: %s", result.id, error)
            if result.kind == "unanswerable":
                return
            if result.source:
                ranks = [i for i, f in enumerate(result.retrieved, 1) if f == result.source]
                result.scores["hit"] = 1.0 if ranks else 0.0
                result.scores["reciprocal_rank"] = 1.0 / ranks[0] if ranks else 0.0
            calls = []
            if contexts:
                calls += [
                    metric(
                        "context_precision",
                        result,
                        precision.ascore(
                            user_input=result.question,
                            reference=result.reference,
                            retrieved_contexts=contexts,
                        ),
                    ),
                    metric(
                        "context_recall",
                        result,
                        recall.ascore(
                            user_input=result.question,
                            retrieved_contexts=contexts,
                            reference=result.reference,
                        ),
                    ),
                ]
            if contexts and result.error is None and not _abstains(result.answer):
                calls += [
                    metric(
                        "faithfulness",
                        result,
                        faithfulness.ascore(
                            user_input=result.question,
                            response=result.answer,
                            retrieved_contexts=contexts,
                        ),
                    ),
                    metric(
                        "answer_relevancy",
                        result,
                        relevancy.ascore(user_input=result.question, response=result.answer),
                    ),
                ]
            await asyncio.gather(*calls)

    await asyncio.gather(*(one(r) for r in results))


def _abstains(answer: str) -> bool:
    lower = answer.lower()
    return any(phrase in lower for phrase in ABSTENTION)


def run(pairs: Sequence[Pair], config: RunConfig) -> dict:
    """Answers and scores the pairs; returns the report (see report.py)."""
    meter = UsageMeter()
    started = time.perf_counter()
    results = answer_all(pairs, config, meter)
    logger.info("Answered %d questions in %.0f s", len(results), time.perf_counter() - started)
    asyncio.run(score_all(results, config, meter))
    for result in results:
        result.__dict__.pop("_contexts", None)
    settings = retrieval_settings(config.retrieval)
    return {
        "config": {
            **{
                k: str(v) if isinstance(v, Provider) else v
                for k, v in asdict(config).items()
                if k not in ("api_key", "retrieval")
            },
            "retrieval": {k: getattr(settings, k) for k in RETRIEVAL_SETTINGS},
        },
        "questions": len(results),
        "seconds": round(time.perf_counter() - started),
        "usage": meter.summary(),
        "results": [asdict(r) for r in results],
    }
