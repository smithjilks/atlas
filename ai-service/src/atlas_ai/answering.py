"""The query use case: who is asking → their workspace's model → (history → standalone question)
→ retrieve → prompt → generate → citations → save the turn."""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from starlette.concurrency import run_in_threadpool

from atlas_ai.auth import Caller
from atlas_ai.citations import Citation, cite
from atlas_ai.conversations import Conversations, Turn
from atlas_ai.followups import standalone_question
from atlas_ai.guard import Guard, StreamMasker
from atlas_ai.guard.grounding import Grounding
from atlas_ai.instructions import with_instructions
from atlas_ai.model_access import ModelAccess, ModelSettings
from atlas_ai.models import ChatModel, Completion, Message, ModelFactory, TextDelta
from atlas_ai.prompting import SYSTEM_PROMPT, user_message
from atlas_ai.retrieval import Passage, Retriever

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
    model: ChatModel
    passages: list[Passage]
    started: float
    retrieval_ms: float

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
    ) -> None:
        self._settings = settings
        self._retriever = retriever
        self._models = models
        self._conversations = conversations
        self._guard = guard

    @property
    def guard(self) -> Guard | None:
        """The guardrails Ask runs under, shared with the assistant."""
        return self._guard

    @property
    def retriever(self) -> Retriever:
        """The retrieval Ask uses, shared with the assistant's document search."""
        return self._retriever

    def answer(self, caller: Caller, question: str) -> Answer:
        """One question on its own, answered in full."""
        prepared = self.prepare(caller, question)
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
        model = self._models.for_workspace(access)
        # Injections are refused here (GuardBlockedError); personal data is masked before the
        # question goes to the provider.
        for_model = self._guard.check_question(caller, question) if self._guard else question
        standalone = for_model
        if conversation_id and self._conversations:
            history = self._conversations.history(caller.token, conversation_id)
            standalone = standalone_question(model, history, for_model)
        retrieving = time.perf_counter()
        passages = self._retriever.retrieve(caller.tenant_id, standalone)
        if self._guard:
            passages = self._guard.screen_passages(caller.tenant_id, passages).kept
        return PreparedQuestion(
            caller,
            question,
            standalone,
            conversation_id,
            access,
            model,
            passages,
            started,
            (time.perf_counter() - retrieving) * 1000,
        )

    async def stream(self, prepared: PreparedQuestion) -> AsyncIterator[Token | Finished]:
        """Yields the answer's text as it is generated, then Finished with the citations once the
        turn is saved. If the asker goes away, the model request is closed and nothing is saved."""
        generating = time.perf_counter()
        first_token_ms: float | None = None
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
        provider = prepared.access.provider.value
        if not self._guard:
            return Answer(cited.text, cited.citations, completion.model, provider)
        reviewed = self._guard.review_answer(prepared.caller, cited.text, prepared.passages)
        citations = [] if reviewed.leaked else cited.citations
        return Answer(reviewed.text, citations, completion.model, provider, reviewed.grounding)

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
            "Answered for tenant %s with %s %s: %d passages, %d cited, retrieval %.0f ms, "
            "first token %s, generation %.0f ms, tokens in %s out %s%s",
            prepared.caller.tenant_id,
            prepared.access.provider.value,
            completion.model,
            len(prepared.passages),
            len(answer.citations),
            prepared.retrieval_ms,
            "n/a" if first_token_ms is None else f"{first_token_ms:.0f} ms",
            _ms(generating),
            completion.input_tokens,
            completion.output_tokens,
            "" if prepared.standalone == prepared.question else ", follow-up rewritten",
        )


def _ms(since: float) -> float:
    return (time.perf_counter() - since) * 1000
