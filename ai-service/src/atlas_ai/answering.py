"""The query use case: who is asking → their workspace's model → retrieve → prompt → generate →
citations."""

import logging
import time
from dataclasses import dataclass

from atlas_ai.auth import Caller
from atlas_ai.citations import Citation, cite
from atlas_ai.model_access import ModelSettings
from atlas_ai.models import Message, ModelFactory
from atlas_ai.prompting import SYSTEM_PROMPT, user_message
from atlas_ai.retrieval import Retriever

logger = logging.getLogger(__name__)

NOTHING_FOUND = "I don't know. I couldn't find anything about that in this workspace's documents."


@dataclass(frozen=True)
class Answer:
    text: str
    citations: list[Citation]
    model: str | None
    provider: str | None


class QuestionAnswering:
    def __init__(self, settings: ModelSettings, retriever: Retriever, models: ModelFactory) -> None:
        self._settings = settings
        self._retriever = retriever
        self._models = models

    def answer(self, caller: Caller, question: str) -> Answer:
        # Settings first: a workspace without a model learns that before anything else runs.
        access = self._settings.for_caller(caller.token)
        started = time.perf_counter()
        passages = self._retriever.retrieve(caller.tenant_id, question)
        retrieved = time.perf_counter()
        if not passages:
            return Answer(NOTHING_FOUND, [], None, access.provider.value)
        model = self._models.for_workspace(access)
        completion = model.complete(
            SYSTEM_PROMPT, [Message("user", user_message(question, passages))]
        )
        cited = cite(completion.text, passages)
        logger.info(
            "Answered for tenant %s with %s %s: %d passages, %d cited, retrieval %.0f ms, "
            "generation %.0f ms, tokens in %s out %s",
            caller.tenant_id,
            access.provider.value,
            completion.model,
            len(passages),
            len(cited.citations),
            (retrieved - started) * 1000,
            (time.perf_counter() - retrieved) * 1000,
            completion.input_tokens,
            completion.output_tokens,
        )
        return Answer(cited.text, cited.citations, completion.model, access.provider.value)
