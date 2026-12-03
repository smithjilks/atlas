"""Each workspace's own model, for work done on its documents (entity extraction).

The worker acts for no member, so it asks core for a tenant's settings with the worker token.
Anthropic is called through its SDK; OpenAI, DeepSeek and Ollama through the OpenAI-compatible
chat API each of them serves.
"""

import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from urllib.parse import urlsplit

import anthropic
import httpx
import openai

from atlas_ingest import telemetry

OPENAI_BASE_URL = "https://api.openai.com/v1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class Provider(StrEnum):
    ANTHROPIC = "ANTHROPIC"
    OPENAI = "OPENAI"
    DEEPSEEK = "DEEPSEEK"
    OLLAMA = "OLLAMA"


@dataclass(frozen=True)
class ModelAccess:
    provider: Provider
    model: str
    base_url: str | None
    api_key: str | None

    def __repr__(self) -> str:
        return f"ModelAccess(provider={self.provider}, model={self.model!r}, api_key=***)"


class ModelUnusableError(Exception):
    """The workspace's model can't be used as configured (key rejected, no such model, a host
    that isn't allowed). Retrying won't help; an admin has to change the settings."""


class TenantModels(Protocol):
    def for_tenant(self, tenant_id: uuid.UUID) -> ModelAccess | None:
        """The tenant's model settings, or None if it hasn't chosen a model."""
        ...


class CoreTenantModels:
    """Asks core for every document rather than caching keys, so a removed key stops being used
    at once."""

    HEADER = "X-Atlas-Worker-Token"

    def __init__(self, core_url: str, worker_token: str, timeout: float = 5.0) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=timeout)
        self._worker_token = worker_token

    def for_tenant(self, tenant_id: uuid.UUID) -> ModelAccess | None:
        response = self._client.get(
            f"/internal/tenants/{tenant_id}/model-access",
            headers={self.HEADER: self._worker_token},
        )
        if response.status_code == 404:
            return None
        response.raise_for_status()
        body = response.json()
        return ModelAccess(
            Provider(body["provider"]), body["model"], body.get("baseUrl"), body.get("apiKey")
        )

    def close(self) -> None:
        self._client.close()


class TextModel(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


class AnthropicTextModel:
    def __init__(self, client: anthropic.Anthropic, model: str, max_tokens: int) -> None:
        self._client = client
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, system: str, prompt: str) -> str:
        try:
            response = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": prompt}],
            )
        except (
            anthropic.AuthenticationError,
            anthropic.PermissionDeniedError,
            anthropic.NotFoundError,
        ) as error:
            raise ModelUnusableError(f"Anthropic refused {self._model!r}: {error}") from error
        return "".join(block.text for block in response.content if block.type == "text")


class OpenAICompatibleTextModel:
    def __init__(
        self,
        client: openai.OpenAI,
        model: str,
        max_tokens: int,
        newer_token_limit: bool,
        provider: str = "openai",
    ) -> None:
        self._client = client
        self._model = model
        self._provider = provider
        # OpenAI's current models take max_completion_tokens; DeepSeek and Ollama take max_tokens.
        self._limit = (
            {"max_completion_tokens": max_tokens}
            if newer_token_limit
            else {"max_tokens": max_tokens}
        )

    def complete(self, system: str, prompt: str) -> str:
        try:
            with telemetry.generation(self._provider, self._model) as span:
                response = self._client.chat.completions.create(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    **self._limit,
                )
                usage = response.usage
                telemetry.usage(
                    span,
                    response.model,
                    usage.prompt_tokens if usage else None,
                    usage.completion_tokens if usage else None,
                )
        except (
            openai.AuthenticationError,
            openai.PermissionDeniedError,
            openai.NotFoundError,
        ) as error:
            raise ModelUnusableError(f"The provider refused {self._model!r}: {error}") from error
        choice = response.choices[0] if response.choices else None
        return (choice.message.content or "") if choice else ""


class TextModelFactory:
    """Rate limits and connection errors are left to propagate: they pass, so the event is
    retried."""

    def __init__(self, max_tokens: int, timeout: float, ollama_hosts: frozenset[str]) -> None:
        self._max_tokens = max_tokens
        self._timeout = timeout
        self._ollama_hosts = ollama_hosts

    def for_access(self, access: ModelAccess) -> TextModel:
        options = {"timeout": self._timeout, "max_retries": 3}
        match access.provider:
            case Provider.ANTHROPIC:
                client = anthropic.Anthropic(api_key=_key(access), **options)
                return AnthropicTextModel(client, access.model, self._max_tokens)
            case Provider.OPENAI:
                client = openai.OpenAI(api_key=_key(access), base_url=OPENAI_BASE_URL, **options)
                return OpenAICompatibleTextModel(
                    client, access.model, self._max_tokens, True, "openai"
                )
            case Provider.DEEPSEEK:
                client = openai.OpenAI(api_key=_key(access), base_url=DEEPSEEK_BASE_URL, **options)
                return OpenAICompatibleTextModel(
                    client, access.model, self._max_tokens, False, "deepseek"
                )
            case Provider.OLLAMA:
                client = openai.OpenAI(
                    api_key="ollama", base_url=self._ollama_url(access.base_url), **options
                )
                return OpenAICompatibleTextModel(
                    client, access.model, self._max_tokens, False, "ollama"
                )

    def _ollama_url(self, base_url: str | None) -> str:
        # The worker calls this address, so an open list would let a workspace admin reach any
        # host on the worker's network.
        host = (urlsplit(base_url or "").hostname or "").lower()
        if host not in self._ollama_hosts:
            raise ModelUnusableError(f"Ollama at {host or 'that address'} isn't allowed")
        return base_url.rstrip("/") + "/v1"


def _key(access: ModelAccess) -> str:
    if not access.api_key:
        raise ModelUnusableError("The workspace has no API key for this provider")
    return access.api_key
