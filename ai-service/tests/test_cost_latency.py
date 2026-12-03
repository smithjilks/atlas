"""The fast model, the fallback provider, the answer cache and usage records."""

import asyncio
from decimal import Decimal
from uuid import uuid4

import pytest

from atlas_ai.answering import QuestionAnswering, Token
from atlas_ai.auth import Caller
from atlas_ai.cache import CORPUS_VERSION_KEY, CachedAnswer, RedisAnswerCache
from atlas_ai.citations import Citation
from atlas_ai.guard.grounding import Grounding
from atlas_ai.instructions import WorkspaceInstructions
from atlas_ai.model_access import CoreModelSettings, Fallback, ModelAccess, Provider
from atlas_ai.model_routing import ModelRouter, routed_model
from atlas_ai.models import Completion, Failure, ModelError, TextDelta
from atlas_ai.pricing import Prices
from atlas_ai.usage import Usage
from tests.test_query import LEAVE, TENANT, FakeSettings, Retriever

MAIN = ModelAccess(
    Provider.ANTHROPIC,
    "claude-sonnet-5-5",
    None,
    "sk-ant-main",
    fast_model="claude-haiku-5-5",
    fallback=Fallback(Provider.OPENAI, "gpt-x", None, "sk-openai"),
)
CALLER = Caller(uuid4(), TENANT, "good")


class Model:
    def __init__(self, name: str, fail: Failure | None = None, fail_after: int | None = None):
        self.name, self.fail, self.fail_after = name, fail, fail_after
        self.calls = 0

    def complete(self, system, messages) -> Completion:
        self.calls += 1
        if self.fail:
            raise ModelError(self.fail, f"{self.name} failed")
        return Completion("Leave is 25 days [1].", self.name, 1000, 100)

    async def stream(self, system, messages):
        self.calls += 1
        for i, word in enumerate(["Leave ", "is ", "25 ", "days ", "[1]."]):
            if self.fail and (self.fail_after or 0) == i:
                raise ModelError(self.fail, f"{self.name} failed")
            yield TextDelta(word)
        yield Completion("Leave is 25 days [1].", self.name, 1000, 100)


class Models:
    """Hands out a model per (provider, model) and remembers which were asked for."""

    def __init__(self, **failures: tuple[Failure, int | None]) -> None:
        self.models: dict[str, Model] = {}
        self.failures = failures

    def for_workspace(self, access: ModelAccess) -> Model:
        fail, after = self.failures.get(access.model.replace("-", "_"), (None, None))
        return self.models.setdefault(access.model, Model(access.model, fail, after))


class Usages:
    def __init__(self) -> None:
        self.records: list[Usage] = []

    def record(self, usage: Usage) -> None:
        self.records.append(usage)


# The router


@pytest.mark.parametrize(
    "question",
    ["What are core hours?", "Who approves travel expenses?", "How many days of leave do I get?"],
)
def test_simple_lookups_go_to_the_fast_model(question):
    assert ModelRouter().route(question) == "fast"


@pytest.mark.parametrize(
    "question",
    [
        "Why do contractors get less leave than employees?",
        "Compare the travel policy with the expenses policy.",
        "Summarise the onboarding process for new engineers.",
        "What is the difference between sick leave and personal leave?",
        "How does the approval process work for purchases above the limit set by finance?",
        "What are core hours? And who approves overtime?",
        "I work four days a week. How much annual leave do I get?",
        "A 3,000 euro trip to Berlin: who needs to approve it?",
        "If deliveries were late, what credit does the customer get?",
        "Who commands a SEV1, and what can they approve?",
        "What can the person who signs a contractor's contract approve?",
    ],
)
def test_questions_that_need_reasoning_go_to_the_main_model(question):
    assert ModelRouter().route(question) == "main"


def test_without_a_fast_model_every_question_uses_the_main_model():
    access = ModelAccess(Provider.ANTHROPIC, "claude-sonnet-5-5", None, "k")
    assert routed_model(Models(), access, "fast").route == "main"
    answering = QuestionAnswering(
        FakeSettings(access), Retriever([LEAVE]), Models(), router=ModelRouter()
    )
    assert answering.prepare(CALLER, "What are core hours?").model.access.model == access.model


def test_ask_routes_a_simple_question_to_the_fast_model_and_records_it():
    usages = Usages()
    answering = QuestionAnswering(
        FakeSettings(MAIN), Retriever([LEAVE]), Models(), router=ModelRouter(), usage=usages
    )
    answer = answering.answer(CALLER, "How many days of leave do I get?")
    assert answer.model == "claude-haiku-5-5"
    (usage,) = usages.records
    assert (usage.feature, usage.route, usage.model) == ("ask", "fast", "claude-haiku-5-5")
    assert (usage.input_tokens, usage.output_tokens) == (1000, 100)
    # Haiku 5.5: $0.10 in, $0.50 out per million tokens.
    assert usage.cost_usd == Decimal("0.000150")


# The fallback provider


def test_an_outage_or_rate_limit_falls_back_to_the_other_provider():
    for failure in (Failure.RATE_LIMITED, Failure.UNREACHABLE, Failure.FAILED):
        models = Models(claude_sonnet_5_5=(failure, None))
        routed = routed_model(models, MAIN)
        assert routed.complete("s", []).model == "gpt-x"
        assert (routed.route, routed.access.provider) == ("fallback", Provider.OPENAI)


@pytest.mark.parametrize("failure", [Failure.BAD_KEY, Failure.UNKNOWN_MODEL, Failure.REFUSED])
def test_a_bad_key_or_model_does_not_fall_back(failure):
    models = Models(claude_sonnet_5_5=(failure, None))
    with pytest.raises(ModelError) as raised:
        routed_model(models, MAIN).complete("s", [])
    assert raised.value.failure is failure
    assert "gpt-x" not in models.models


def test_without_a_fallback_the_error_reaches_the_asker():
    access = ModelAccess(Provider.ANTHROPIC, "claude-sonnet-5-5", None, "k")
    with pytest.raises(ModelError):
        routed_model(Models(claude_sonnet_5_5=(Failure.RATE_LIMITED, None)), access).complete(
            "s", []
        )


async def _drain(stream) -> list:
    return [event async for event in stream]


def test_a_stream_falls_back_before_its_first_word_but_not_after():
    before = routed_model(Models(claude_sonnet_5_5=(Failure.RATE_LIMITED, 0)), MAIN)
    events = asyncio.run(_drain(before.stream("s", [])))
    assert events[-1].model == "gpt-x"
    assert "".join(e.text for e in events if isinstance(e, TextDelta)) == "Leave is 25 days [1]."

    after = routed_model(Models(claude_sonnet_5_5=(Failure.RATE_LIMITED, 2)), MAIN)
    with pytest.raises(ModelError):
        asyncio.run(_drain(after.stream("s", [])))


def test_ask_records_the_fallback_that_answered():
    usages = Usages()
    answering = QuestionAnswering(
        FakeSettings(MAIN),
        Retriever([LEAVE]),
        Models(claude_sonnet_5_5=(Failure.UNREACHABLE, 0)),
        usage=usages,
    )
    prepared = answering.prepare(CALLER, "Why is leave 25 days?")

    async def run():
        return [e async for e in answering.stream(prepared)]

    events = asyncio.run(run())
    assert events[-1].answer.provider == "OPENAI"
    (usage,) = usages.records
    assert (usage.route, usage.provider, usage.model) == ("fallback", "OPENAI", "gpt-x")
    assert usage.cost_usd is None  # no published price for this model


# Prices


def test_prices_come_from_the_table_ollama_is_free_and_unknown_models_have_no_cost():
    prices = Prices()
    assert prices.cost(Provider.ANTHROPIC, "claude-opus-5-5", 1_000_000, 1_000_000) == Decimal(
        "24.000000"
    )
    assert prices.cost(Provider.OLLAMA, "llama3.2", 5000, 500) == Decimal(0)
    assert prices.cost(Provider.DEEPSEEK, "deepseek-chat", 5000, 500) is None
    custom = Prices.from_setting('{"deepseek-chat": [0.5, 2]}')
    assert custom.cost(Provider.DEEPSEEK, "deepseek-chat", 1_000_000, 0) == Decimal("0.500000")


# Core's model access


def test_core_model_access_carries_the_fast_model_and_fallback(httpx_mock_core):
    access = httpx_mock_core(
        {
            "provider": "ANTHROPIC",
            "model": "claude-sonnet-5-5",
            "apiKey": "k",
            "fastModel": "claude-haiku-5-5",
            "fallback": {"provider": "OPENAI", "model": "gpt-x", "apiKey": "sk-secret-o"},
        }
    )
    assert access.fast_model == "claude-haiku-5-5"
    assert access.fallback == Fallback(Provider.OPENAI, "gpt-x", None, "sk-secret-o")
    assert access.fallback_access().api_key == "sk-secret-o"
    assert "sk-secret-o" not in repr(access.fallback)
    plain = httpx_mock_core({"provider": "ANTHROPIC", "model": "m", "apiKey": "k"})
    assert (plain.fast_model, plain.fallback, plain.fallback_access()) == (None, None, None)


@pytest.fixture
def httpx_mock_core(monkeypatch):
    def respond(body: dict) -> ModelAccess:
        import httpx2 as httpx

        settings = CoreModelSettings("http://core", "token")
        settings._client = httpx.Client(
            base_url="http://core",
            transport=httpx.MockTransport(lambda request: httpx.Response(200, json=body)),
        )
        return settings.for_caller("t")

    return respond


# The answer cache


class Embedder:
    """Fixed vectors: questions about leave point one way, anything else another."""

    def embed(self, question: str) -> list[float]:
        if "leave" in question:
            return [1.0, 0.0, 0.0, 0.0] if "sick" not in question else [0.8, 0.6, 0.0, 0.0]
        return [0.0, 0.0, 1.0, 0.0]


ANSWER = CachedAnswer(
    "Leave is 25 days [1].",
    [Citation(1, "doc-1", "handbook.pdf", ("Handbook", "Leave"), (3,), "Leave is 25 days.")],
    "claude-sonnet-5-5",
    "anthropic",
    Grounding(1, 1),
)


def test_the_cache_returns_an_answer_for_the_same_question_only(redis_client):
    tenant = uuid4()
    cache = RedisAnswerCache(redis_client, Embedder())
    assert cache.lookup(tenant, MAIN, "How much leave do I get?") is None
    cache.store(tenant, MAIN, "How much leave do I get?", ANSWER)
    hit = cache.lookup(tenant, MAIN, "how much LEAVE do i get?")
    assert hit is not None
    assert (hit.text, hit.citations, hit.grounding) == (
        ANSWER.text,
        ANSWER.citations,
        ANSWER.grounding,
    )
    # Cosine 0.8: related, but not the same question.
    assert cache.lookup(tenant, MAIN, "How much sick leave do I get?") is None
    assert cache.lookup(tenant, MAIN, "What are core hours?") is None


def test_the_cache_is_per_workspace_and_per_settings(redis_client):
    tenant = uuid4()
    cache = RedisAnswerCache(redis_client, Embedder())
    cache.store(tenant, MAIN, "How much leave do I get?", ANSWER)
    assert cache.lookup(uuid4(), MAIN, "How much leave do I get?") is None
    other_model = ModelAccess(Provider.ANTHROPIC, "claude-opus-5-5", None, "k")
    assert cache.lookup(tenant, other_model, "How much leave do I get?") is None
    instructed = ModelAccess(
        MAIN.provider,
        MAIN.model,
        None,
        "k",
        instructions=WorkspaceInstructions(2, "Be brief.", None),
        fast_model=MAIN.fast_model,
    )
    assert cache.lookup(tenant, instructed, "How much leave do I get?") is None


def test_indexing_a_document_invalidates_the_workspace_s_answers(redis_client):
    tenant = uuid4()
    cache = RedisAnswerCache(redis_client, Embedder())
    cache.store(tenant, MAIN, "How much leave do I get?", ANSWER)
    redis_client.incr(CORPUS_VERSION_KEY.format(tenant_id=tenant))
    assert cache.lookup(tenant, MAIN, "How much leave do I get?") is None


def test_a_cache_that_is_down_never_stops_an_answer():
    class Broken:
        def __getattr__(self, name):
            raise ConnectionError("redis is down")

    cache = RedisAnswerCache(Broken(), Embedder())
    assert cache.lookup(uuid4(), MAIN, "How much leave do I get?") is None
    cache.store(uuid4(), MAIN, "How much leave do I get?", ANSWER)


def test_ask_answers_a_repeat_from_the_cache_without_retrieval_or_a_model(redis_client):
    usages = Usages()
    models = Models()
    retriever = Retriever([LEAVE])
    access = ModelAccess(Provider.ANTHROPIC, "claude-sonnet-5-5", None, "k")
    answering = QuestionAnswering(
        FakeSettings(access),
        retriever,
        models,
        cache=RedisAnswerCache(redis_client, Embedder()),
        usage=usages,
    )
    caller = Caller(uuid4(), uuid4(), "good")
    first = answering.answer(caller, "How much leave do I get?")

    async def run():
        prepared = answering.prepare(caller, "How much leave do I get?")
        return [e async for e in answering.stream(prepared)]

    events = asyncio.run(run())
    assert [e.text for e in events if isinstance(e, Token)] == [first.text]
    assert events[-1].answer.citations == first.citations
    assert len(retriever.questions) == 1
    assert models.models["claude-sonnet-5-5"].calls == 1
    assert [u.route for u in usages.records] == ["main", "cache"]
    assert (usages.records[1].input_tokens, usages.records[1].cost_usd) == (0, Decimal(0))


def test_answers_without_citations_are_not_cached(redis_client):
    class Uncited(Model):
        def complete(self, system, messages):
            return Completion("I don't know.", self.name, 10, 3)

    class UncitedModels(Models):
        def for_workspace(self, access):
            return self.models.setdefault(access.model, Uncited(access.model))

    access = ModelAccess(Provider.ANTHROPIC, "claude-sonnet-5-5", None, "k")
    cache = RedisAnswerCache(redis_client, Embedder())
    caller = Caller(uuid4(), uuid4(), "good")
    QuestionAnswering(
        FakeSettings(access), Retriever([LEAVE]), UncitedModels(), cache=cache
    ).answer(caller, "How much leave do I get?")
    assert cache.lookup(caller.tenant_id, access, "How much leave do I get?") is None
