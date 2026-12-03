"""The query use case: who is asking → their workspace's model → (history → standalone question)
→ retrieve → prompt → generate → citations → save the turn."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from opentelemetry import trace
from starlette.concurrency import run_in_threadpool

from atlas_ai import telemetry
from atlas_ai.auth import Caller
from atlas_ai.cache import AnswerCache, CachedAnswer
from atlas_ai.citations import Citation, cite
from atlas_ai.conversations import Conversations, Turn
from atlas_ai.followups import standalone_question
from atlas_ai.guard import Guard, StreamMasker
from atlas_ai.guard.grounding import Grounding
from atlas_ai.instructions import with_instructions
from atlas_ai.model_access import ModelAccess, ModelSettings
from atlas_ai.model_routing import ModelRouter, RoutedModel, routed_model
from atlas_ai.models import Completion, Message, ModelFactory, TextDelta
from atlas_ai.pricing import Prices
from atlas_ai.prompting import SYSTEM_PROMPT, user_message
from atlas_ai.retrieval import Passage, Retriever
from atlas_ai.usage import NoUsageLog, Usage, UsageLog

logger = logging.getLogger(__name__)

NOTHING_FOUND = "I don't know. I couldn't find anything about that in this workspace's documents."


@dataclass(frozen=True)
class Answer:
    text: str
    citations: list[Citation]
    model: str | None
    provider: str | None
    # How well the cited sentences are supported by their sources, when the guard checked.
    grounding: Grounding | None = None


@dataclass(frozen=True)
class PreparedQuestion:
    """Everything decided before the answer starts streaming, so problems with the workspace's
    model, the conversation or retrieval are ordinary errors rather than a broken stream."""

    caller: Caller
    question: str
    standalone: str
    conversation_id: str | None
    access: ModelAccess
    # The model chosen for this question (main or fast), with the fallback provider behind it.
    model: RoutedModel
    passages: list[Passage]
    started: float
    retrieval_ms: float
    # An earlier answer to the same question, from the cache: no retrieval, no model call.
    cached: CachedAnswer | None = None

    @property
    def system_prompt(self) -> str:
        """The platform's rules, then the workspace's own instructions if it has any."""
        return with_instructions(SYSTEM_PROMPT, self.access.instructions)


@dataclass(frozen=True)
class Token:
    text: str


@dataclass(frozen=True)
class Finished:
    """The last event: the cited answer and where it was saved (None when saving failed)."""

    answer: Answer
    conversation_id: str | None
    message_id: str | None


class QuestionAnswering:
    def __init__(
        self,
        settings: ModelSettings,
        retriever: Retriever,
        models: ModelFactory,
        conversations: Conversations | None = None,
        guard: Guard | None = None,
        router: ModelRouter | None = None,
        cache: AnswerCache | None = None,
        usage: UsageLog | None = None,
        prices: Prices | None = None,
    ) -> None:
        self._settings = settings
        self._retriever = retriever
        self._models = models
        self._conversations = conversations
        self._guard = guard
        self._router = router
        self._cache = cache
        self._usage = usage or NoUsageLog()
        self._prices = prices or Prices()

    @property
    def guard(self) -> Guard | None:
        """The guardrails Ask runs under, shared with the assistant."""
        return self._guard

    @property
    def usage(self) -> UsageLog:
        """Where answers' costs are recorded, shared with the assistant."""
        return self._usage

    @property
    def prices(self) -> Prices:
        return self._prices

    @property
    def retriever(self) -> Retriever:
        """The retrieval Ask uses, shared with the assistant's document search."""
        return self._retriever

    def answer(self, caller: Caller, question: str) -> Answer:
        """One question on its own, answered in full."""
        prepared = self.prepare(caller, question)
        if prepared.cached:
            answer = _from_cache(prepared.cached)
            self._record(prepared, None)
            return answer
        if not prepared.passages:
            return Answer(NOTHING_FOUND, [], None, prepared.access.provider.value)
        generating = time.perf_counter()
        completion = prepared.model.complete(
            prepared.system_prompt,
            [Message("user", user_message(prepared.standalone, prepared.passages))],
        )
        answer = self._cited(prepared, completion)
        self._log(prepared, completion, answer, generating, first_token_ms=None)
        return answer

    def prepare(
        self, caller: Caller, question: str, conversation_id: str | None = None
    ) -> PreparedQuestion:
        started = time.perf_counter()
        # Settings first: a workspace without a model learns that before anything else runs.
        access = self._settings.for_caller(caller.token)
        # Injections are refused here (GuardBlockedError); personal data is masked before the
        # question goes to the provider.
        with telemetry.span("guard question"):
            for_model = self._guard.check_question(caller, question) if self._guard else question
        standalone = for_model
        if conversation_id and self._conversations:
            history = self._conversations.history(caller.token, conversation_id)
            # Rewriting a follow-up is a small job: the fast model does it if there is one.
            rewriter = routed_model(self._models, access, "fast")
            standalone = standalone_question(rewriter, history, for_model)
        with telemetry.span("answer cache lookup") as lookup:
            cached = (
                self._cache.lookup(caller.tenant_id, access, standalone) if self._cache else None
            )
            lookup.set_attribute("atlas.cache.hit", cached is not None)
        if cached:
            return PreparedQuestion(
                caller,
                question,
                standalone,
                conversation_id,
                access,
                routed_model(self._models, access),
                [],
                started,
                0.0,
                cached,
            )
        retrieving = time.perf_counter()
        with telemetry.span("retrieve") as retrieval:
            passages = self._retriever.retrieve(caller.tenant_id, standalone)
            retrieval.set_attribute("atlas.passages", len(passages))
        if self._guard:
            with telemetry.span("guard passages") as screening:
                screened = self._guard.screen_passages(caller.tenant_id, passages)
                screening.set_attribute(
                    "atlas.passages.withheld", len(passages) - len(screened.kept)
                )
                passages = screened.kept
        route = self._router.route(standalone) if self._router and access.fast_model else "main"
        trace.get_current_span().set_attribute("atlas.route", route)
        return PreparedQuestion(
            caller,
            question,
            standalone,
            conversation_id,
            access,
            routed_model(self._models, access, route),
            passages,
            started,
            (time.perf_counter() - retrieving) * 1000,
        )

    async def stream(self, prepared: PreparedQuestion) -> AsyncIterator[Token | Finished]:
        """Yields the answer's text as it is generated, then Finished with the citations once the
        turn is saved. If the asker goes away, the model request is closed and nothing is saved."""
        generating = time.perf_counter()
        first_token_ms: float | None = None
        if prepared.cached:
            answer = _from_cache(prepared.cached)
            yield Token(answer.text)
            conversation_id, message_id = await self._save(prepared, answer)
            self._record(prepared, None)
            yield Finished(answer, conversation_id, message_id)
            return
        if not prepared.passages:
            first_token_ms = (time.perf_counter() - prepared.started) * 1000
            yield Token(NOTHING_FOUND)
            answer = Answer(NOTHING_FOUND, [], None, prepared.access.provider.value)
            completion = None
        else:
            completion = None
            messages = [Message("user", user_message(prepared.standalone, prepared.passages))]
            events = prepared.model.stream(prepared.system_prompt, messages)
            masker = StreamMasker(self._guard) if self._guard else None
            try:
                async for event in events:
                    if isinstance(event, TextDelta):
                        text = masker.feed(event.text) if masker else event.text
                        if not text:
                            continue
                        if first_token_ms is None:
                            first_token_ms = (time.perf_counter() - prepared.started) * 1000
                            logger.info("First token after %.0f ms", first_token_ms)
                        yield Token(text)
                    elif isinstance(event, Completion):
                        completion = event
                if masker and (rest := masker.flush()):
                    yield Token(rest)
            except (asyncio.CancelledError, GeneratorExit):
                logger.info("Stopped by the asker after %.0f ms; not saved", _ms(prepared.started))
                raise
            finally:
                await events.aclose()
            answer = self._cited(prepared, completion)
        conversation_id, message_id = await self._save(prepared, answer)
        if completion is not None:
            self._log(prepared, completion, answer, generating, first_token_ms)
        yield Finished(answer, conversation_id, message_id)

    def _cited(self, prepared: PreparedQuestion, completion: Completion) -> Answer:
        cited = cite(completion.text, prepared.passages)
        # Whoever answered: the fallback provider if the chosen one was down.
        provider = prepared.model.access.provider.value
        if not self._guard:
            answer = Answer(cited.text, cited.citations, completion.model, provider)
        else:
            with telemetry.span("guard answer"):
                reviewed = self._guard.review_answer(prepared.caller, cited.text, prepared.passages)
            citations = [] if reviewed.leaked else cited.citations
            answer = Answer(
                reviewed.text, citations, completion.model, provider, reviewed.grounding
            )
        self._remember(prepared, answer)
        return answer

    def _remember(self, prepared: PreparedQuestion, answer: Answer) -> None:
        """Caches answers worth repeating: cited, and with every cited sentence supported."""
        if not self._cache or not answer.citations:
            return
        if answer.grounding is not None and answer.grounding.unsupported:
            return
        self._cache.store(
            prepared.caller.tenant_id,
            prepared.access,
            prepared.standalone,
            CachedAnswer(
                answer.text, answer.citations, answer.model, answer.provider, answer.grounding
            ),
        )

    def _record(self, prepared: PreparedQuestion, completion: Completion | None) -> None:
        latency_ms = int(_ms(prepared.started))
        if completion is None:  # from the cache
            cached = prepared.cached
            self._usage.record(
                Usage(
                    prepared.caller.tenant_id,
                    prepared.caller.user_id,
                    "ask",
                    "cache",
                    cached.provider if cached else None,
                    cached.model if cached else None,
                    0,
                    0,
                    self._prices.cost(prepared.access.provider, prepared.access.model, 0, 0),
                    latency_ms,
                )
            )
            return
        answered = prepared.model.access
        tokens_in, tokens_out = completion.input_tokens or 0, completion.output_tokens or 0
        self._usage.record(
            Usage(
                prepared.caller.tenant_id,
                prepared.caller.user_id,
                "ask",
                prepared.model.route,
                answered.provider.value,
                answered.model,
                tokens_in,
                tokens_out,
                self._prices.cost(answered.provider, answered.model, tokens_in, tokens_out),
                latency_ms,
            )
        )

    async def _save(
        self, prepared: PreparedQuestion, answer: Answer
    ) -> tuple[str | None, str | None]:
        if self._conversations is None:
            return None, None
        turn = Turn(
            prepared.conversation_id,
            prepared.question,
            answer.text,
            [c.to_json() for c in answer.citations],
            answer.model,
            answer.provider,
        )
        try:
            recorded = await run_in_threadpool(
                self._conversations.record, prepared.caller.token, turn
            )
        except Exception:
            # The member still gets the answer; only reopening it later is lost.
            logger.exception("Couldn't save the turn for tenant %s", prepared.caller.tenant_id)
            return prepared.conversation_id, None
        return recorded.conversation_id, recorded.answer_id

    def _log(
        self,
        prepared: PreparedQuestion,
        completion: Completion,
        answer: Answer,
        generating: float,
        first_token_ms: float | None,
    ) -> None:
        logger.info(
            "Answered for tenant %s with %s %s (%s model): %d passages, %d cited, retrieval "
            "%.0f ms, first token %s, generation %.0f ms, tokens in %s out %s%s",
            prepared.caller.tenant_id,
            prepared.model.access.provider.value,
            completion.model,
            prepared.model.route,
            len(prepared.passages),
            len(answer.citations),
            prepared.retrieval_ms,
            "n/a" if first_token_ms is None else f"{first_token_ms:.0f} ms",
            _ms(generating),
            completion.input_tokens,
            completion.output_tokens,
            "" if prepared.standalone == prepared.question else ", follow-up rewritten",
        )
        self._record(prepared, completion)


def _from_cache(cached: CachedAnswer) -> Answer:
    return Answer(cached.text, cached.citations, cached.model, cached.provider, cached.grounding)


def _ms(since: float) -> float:
    return (time.perf_counter() - since) * 1000
