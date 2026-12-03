"""Calling a workspace's chosen model. Anthropic through its own SDK; OpenAI, DeepSeek and Ollama
through the OpenAI-compatible chat API each of them serves, at their own base URLs."""

import asyncio
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlsplit

import anthropic
import openai

from atlas_ai import telemetry, tooling
from atlas_ai.model_access import ModelAccess, Provider
from atlas_ai.tooling import Reply, ToolCall, ToolSpec, Transcript

OPENAI_BASE_URL = "https://api.openai.com/v1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"


@dataclass(frozen=True)
class Message:
    role: str  # "user" or "assistant"
    content: str


@dataclass(frozen=True)
class Completion:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class TextDelta:
    """A piece of the answer as the model streams it."""

    text: str


class Failure(StrEnum):
    """Why the model couldn't answer, in terms an admin can act on."""

    BAD_KEY = "model_key_rejected"
    UNKNOWN_MODEL = "model_not_found"
    RATE_LIMITED = "model_rate_limited"
    UNREACHABLE = "model_unreachable"
    REFUSED = "model_refused"
    FAILED = "model_failed"


class ModelError(Exception):
    def __init__(self, failure: Failure, detail: str) -> None:
        super().__init__(detail)
        self.failure = failure


class ChatModel(Protocol):
    def complete(self, system: str, messages: Sequence[Message]) -> Completion: ...

    def stream(
        self, system: str, messages: Sequence[Message]
    ) -> AsyncIterator[TextDelta | Completion]:
        """Yields the answer as it is generated, then the whole Completion last. Closing the
        iterator early (the asker pressed stop) closes the request to the provider."""
        ...


class AnthropicChatModel:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_tokens: int,
        timeout: float,
        base_url: str | None = None,
    ) -> None:
        self._client_options = {
            "api_key": api_key,
            "base_url": base_url,
            "timeout": timeout,
            "max_retries": 2,
        }
        self._client = anthropic.Anthropic(**self._client_options)
        self._async: anthropic.AsyncAnthropic | None = None
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, system: str, messages: Sequence[Message]) -> Completion:
        try:
            # No thinking parameter: current models think adaptively by default, and older models
            # a workspace may pick reject the newer settings.
            response = self._client.messages.create(**self._request(system, messages))
        except anthropic.APIError as error:
            raise _anthropic_failure(error, self._model) from error
        if response.stop_reason == "refusal":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        text = "".join(block.text for block in response.content if block.type == "text")
        return Completion(
            text, response.model, response.usage.input_tokens, response.usage.output_tokens
        )

    async def stream(
        self, system: str, messages: Sequence[Message]
    ) -> AsyncIterator[TextDelta | Completion]:
        parts: list[str] = []
        try:
            async with self._async_client().messages.stream(
                **self._request(system, messages)
            ) as stream:
                async for text in stream.text_stream:
                    parts.append(text)
                    yield TextDelta(text)
                final = await stream.get_final_message()
        except anthropic.APIError as error:
            raise _anthropic_failure(error, self._model) from error
        if final.stop_reason == "refusal":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        yield Completion(
            "".join(parts), final.model, final.usage.input_tokens, final.usage.output_tokens
        )

    def respond(self, system: str, transcript: Transcript, tools: Sequence[ToolSpec]) -> Reply:
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=tooling.anthropic_messages(transcript),
                tools=tooling.anthropic_tools(tools),
            )
        except anthropic.APIError as error:
            raise _anthropic_failure(error, self._model) from error
        if response.stop_reason == "refusal":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        return Reply(
            "".join(b.text for b in response.content if b.type == "text"),
            tuple(
                ToolCall(b.id, b.name, dict(b.input))
                for b in response.content
                if b.type == "tool_use"
            ),
            response.model,
            response.usage.input_tokens,
            response.usage.output_tokens,
        )

    def _request(self, system: str, messages: Sequence[Message]) -> dict:
        return {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "system": system,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }

    def _async_client(self) -> anthropic.AsyncAnthropic:
        if self._async is None:
            self._async = anthropic.AsyncAnthropic(**self._client_options)
        return self._async


def _anthropic_failure(error: anthropic.APIError, model: str) -> ModelError:
    match error:
        case anthropic.AuthenticationError():
            return ModelError(Failure.BAD_KEY, "Anthropic rejected the workspace's API key")
        case anthropic.PermissionDeniedError():
            return ModelError(Failure.BAD_KEY, "The API key can't use this model")
        case anthropic.NotFoundError():
            return ModelError(Failure.UNKNOWN_MODEL, f"Anthropic has no model {model!r}")
        case anthropic.RateLimitError():
            return ModelError(Failure.RATE_LIMITED, "Anthropic is rate limiting this key")
        case anthropic.APIConnectionError():
            return ModelError(Failure.UNREACHABLE, "Couldn't reach Anthropic")
        case anthropic.APIStatusError():
            return ModelError(Failure.FAILED, f"Anthropic returned an error ({error.status_code})")
        case _:
            return ModelError(Failure.FAILED, "Anthropic's response couldn't be read")


class OpenAICompatibleChatModel:
    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str,
        model: str,
        max_tokens: int,
        timeout: float,
        newer_token_limit: bool = False,
    ) -> None:
        self._name = name
        self._client_options = {
            "api_key": api_key,
            "base_url": base_url,
            "timeout": timeout,
            "max_retries": 2,
        }
        self._client = openai.OpenAI(**self._client_options)
        self._async: openai.AsyncOpenAI | None = None
        self._model = model
        # OpenAI's current models take max_completion_tokens; DeepSeek and Ollama take max_tokens.
        self._limit = (
            {"max_completion_tokens": max_tokens}
            if newer_token_limit
            else {"max_tokens": max_tokens}
        )

    def complete(self, system: str, messages: Sequence[Message]) -> Completion:
        span = self._generation()
        try:
            response = self._client.chat.completions.create(**self._request(system, messages))
        except openai.APIError as error:
            span.fail(error)
            raise self._failure(error) from error
        usage = response.usage
        span.finish(
            response.model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.finish_reason == "content_filter":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        return Completion(
            choice.message.content or "",
            response.model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )

    async def stream(
        self, system: str, messages: Sequence[Message]
    ) -> AsyncIterator[TextDelta | Completion]:
        parts: list[str] = []
        model, finish, usage = self._model, None, None
        span = self._generation()
        try:
            stream = await self._async_client().chat.completions.create(
                **self._request(system, messages),
                stream=True,
                stream_options={"include_usage": True},
            )
            async with stream:
                async for chunk in stream:
                    model = chunk.model or model
                    usage = chunk.usage or usage
                    if not chunk.choices:
                        continue
                    choice = chunk.choices[0]
                    finish = choice.finish_reason or finish
                    if choice.delta and choice.delta.content:
                        parts.append(choice.delta.content)
                        yield TextDelta(choice.delta.content)
        except openai.APIError as error:
            span.fail(error)
            raise self._failure(error) from error
        except (GeneratorExit, asyncio.CancelledError):
            span.stop()
            raise
        except Exception as error:
            span.fail(error)
            raise
        span.finish(
            model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )
        if finish == "content_filter":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        yield Completion(
            "".join(parts),
            model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )

    def respond(self, system: str, transcript: Transcript, tools: Sequence[ToolSpec]) -> Reply:
        span = self._generation()
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=tooling.openai_messages(system, transcript),
                tools=tooling.openai_tools(tools),
                **self._limit,
            )
        except openai.APIError as error:
            span.fail(error)
            raise self._failure(error) from error
        usage = response.usage
        span.finish(
            response.model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.finish_reason == "content_filter":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        return Reply(
            choice.message.content or "",
            tuple(_openai_call(c) for c in choice.message.tool_calls or ()),
            response.model,
            usage.prompt_tokens if usage else 0,
            usage.completion_tokens if usage else 0,
        )

    def _request(self, system: str, messages: Sequence[Message]) -> dict:
        return {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                *({"role": m.role, "content": m.content} for m in messages),
            ],
            **self._limit,
        }

    def _async_client(self) -> openai.AsyncOpenAI:
        if self._async is None:
            self._async = openai.AsyncOpenAI(**self._client_options)
        return self._async

    def _generation(self) -> telemetry.Generation:
        return telemetry.generation(self._name.lower(), self._model)

    def _failure(self, error: openai.APIError) -> ModelError:
        name = self._name
        match error:
            case openai.AuthenticationError():
                return ModelError(Failure.BAD_KEY, f"{name} rejected the workspace's API key")
            case openai.PermissionDeniedError():
                return ModelError(Failure.BAD_KEY, "The API key can't use this model")
            case openai.NotFoundError():
                return ModelError(Failure.UNKNOWN_MODEL, f"{name} has no model {self._model!r}")
            case openai.RateLimitError():
                return ModelError(Failure.RATE_LIMITED, f"{name} is rate limiting this key")
            case openai.APIConnectionError():
                return ModelError(Failure.UNREACHABLE, f"Couldn't reach {name}")
            case openai.APIStatusError():
                return ModelError(Failure.FAILED, f"{name} returned an error ({error.status_code})")
            case _:
                return ModelError(Failure.FAILED, f"{name}'s response couldn't be read")


def _openai_call(call) -> ToolCall:
    """Arguments arrive as a JSON string; one the model got wrong becomes empty arguments, which the
    tool then rejects with a message the model can correct."""
    import json

    try:
        arguments = json.loads(call.function.arguments or "{}")
    except json.JSONDecodeError:
        arguments = {}
    return ToolCall(call.id, call.function.name, arguments if isinstance(arguments, dict) else {})


class ModelFactory:
    def __init__(self, max_tokens: int, timeout: float, ollama_hosts: frozenset[str]) -> None:
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._ollama_hosts = ollama_hosts

    def for_workspace(self, access: ModelAccess) -> AnthropicChatModel | OpenAICompatibleChatModel:
        match access.provider:
            case Provider.ANTHROPIC:
                return AnthropicChatModel(
                    _key(access), access.model, self._max_tokens, self._timeout
                )
            case Provider.OPENAI:
                return OpenAICompatibleChatModel(
                    "OpenAI",
                    OPENAI_BASE_URL,
                    _key(access),
                    access.model,
                    self._max_tokens,
                    self._timeout,
                    newer_token_limit=True,
                )
            case Provider.DEEPSEEK:
                return OpenAICompatibleChatModel(
                    "DeepSeek",
                    DEEPSEEK_BASE_URL,
                    _key(access),
                    access.model,
                    self._max_tokens,
                    self._timeout,
                )
            case Provider.OLLAMA:
                return OpenAICompatibleChatModel(
                    "Ollama",
                    self._ollama_url(access.base_url),
                    "ollama",
                    access.model,
                    self._max_tokens,
                    self._timeout,
                )

    def _ollama_url(self, base_url: str | None) -> str:
        host = (urlsplit(base_url or "").hostname or "").lower()
        if host not in self._ollama_hosts:
            raise ModelError(
                Failure.UNREACHABLE,
                f"Ollama at {host or 'that address'} isn't on this server's allowed list",
            )
        return base_url.rstrip("/") + "/v1"


def _key(access: ModelAccess) -> str:
    if not access.api_key:
        raise ModelError(Failure.BAD_KEY, "The workspace has no API key for this provider")
    return access.api_key
