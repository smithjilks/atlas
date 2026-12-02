"""Calling a workspace's chosen model. Anthropic through its own SDK; OpenAI, DeepSeek and Ollama
through the OpenAI-compatible chat API each of them serves, at their own base URLs."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlsplit

import anthropic
import openai

from atlas_ai.model_access import ModelAccess, Provider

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


class AnthropicChatModel:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_tokens: int,
        timeout: float,
        base_url: str | None = None,
    ) -> None:
        self._client = anthropic.Anthropic(
            api_key=api_key, base_url=base_url, timeout=timeout, max_retries=2
        )
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, system: str, messages: Sequence[Message]) -> Completion:
        try:
            # No thinking parameter: current models think adaptively by default, and older models
            # a workspace may pick reject the newer settings.
            response = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        except anthropic.AuthenticationError as error:
            raise ModelError(
                Failure.BAD_KEY, "Anthropic rejected the workspace's API key"
            ) from error
        except anthropic.PermissionDeniedError as error:
            raise ModelError(Failure.BAD_KEY, "The API key can't use this model") from error
        except anthropic.NotFoundError as error:
            raise ModelError(
                Failure.UNKNOWN_MODEL, f"Anthropic has no model {self._model!r}"
            ) from error
        except anthropic.RateLimitError as error:
            raise ModelError(Failure.RATE_LIMITED, "Anthropic is rate limiting this key") from error
        except (anthropic.APIConnectionError, anthropic.APITimeoutError) as error:
            raise ModelError(Failure.UNREACHABLE, "Couldn't reach Anthropic") from error
        except anthropic.APIStatusError as error:
            raise ModelError(
                Failure.FAILED, f"Anthropic returned an error ({error.status_code})"
            ) from error
        if response.stop_reason == "refusal":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        text = "".join(block.text for block in response.content if block.type == "text")
        return Completion(
            text, response.model, response.usage.input_tokens, response.usage.output_tokens
        )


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
        self._client = openai.OpenAI(
            api_key=api_key, base_url=base_url, timeout=timeout, max_retries=2
        )
        self._model = model
        # OpenAI's current models take max_completion_tokens; DeepSeek and Ollama take max_tokens.
        self._limit = (
            {"max_completion_tokens": max_tokens}
            if newer_token_limit
            else {"max_tokens": max_tokens}
        )

    def complete(self, system: str, messages: Sequence[Message]) -> Completion:
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": system},
                    *({"role": m.role, "content": m.content} for m in messages),
                ],
                **self._limit,
            )
        except openai.AuthenticationError as error:
            raise ModelError(
                Failure.BAD_KEY, f"{self._name} rejected the workspace's API key"
            ) from error
        except openai.PermissionDeniedError as error:
            raise ModelError(Failure.BAD_KEY, "The API key can't use this model") from error
        except openai.NotFoundError as error:
            raise ModelError(
                Failure.UNKNOWN_MODEL, f"{self._name} has no model {self._model!r}"
            ) from error
        except openai.RateLimitError as error:
            raise ModelError(
                Failure.RATE_LIMITED, f"{self._name} is rate limiting this key"
            ) from error
        except (openai.APIConnectionError, openai.APITimeoutError) as error:
            raise ModelError(Failure.UNREACHABLE, f"Couldn't reach {self._name}") from error
        except openai.APIStatusError as error:
            raise ModelError(
                Failure.FAILED, f"{self._name} returned an error ({error.status_code})"
            ) from error
        choice = response.choices[0] if response.choices else None
        if choice is None or choice.finish_reason == "content_filter":
            raise ModelError(Failure.REFUSED, "The model declined to answer this question")
        usage = response.usage
        return Completion(
            choice.message.content or "",
            response.model,
            usage.prompt_tokens if usage else None,
            usage.completion_tokens if usage else None,
        )


class ModelFactory:
    def __init__(self, max_tokens: int, timeout: float, ollama_hosts: frozenset[str]) -> None:
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._ollama_hosts = ollama_hosts

    def for_workspace(self, access: ModelAccess) -> ChatModel:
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
