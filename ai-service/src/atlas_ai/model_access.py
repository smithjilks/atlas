"""Each workspace's model settings, read from core for the member who is asking."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

import httpx2 as httpx

from atlas_ai.instructions import WorkspaceInstructions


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
    # The workspace's own web search key, for the assistant.
    search_api_key: str | None = None
    # The workspace's active answer instructions, if its admins set any.
    instructions: WorkspaceInstructions | None = None

    def __repr__(self) -> str:
        return f"ModelAccess(provider={self.provider}, model={self.model!r}, api_key=***)"


class NotConfiguredError(Exception):
    """The workspace hasn't chosen a model yet."""


class AccessDeniedError(Exception):
    """Core refused: the caller may not ask in this workspace."""


class ModelSettings(Protocol):
    def for_caller(self, token: str) -> ModelAccess: ...


class CoreModelSettings:
    """Asks core on every question rather than caching keys here: a key an admin removes, or a
    member who is removed, stops working at once."""

    def __init__(self, core_url: str, service_token: str, timeout: float = 5.0) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=timeout)
        self._service_token = service_token

    def for_caller(self, token: str) -> ModelAccess:
        response = self._client.get(
            "/internal/model-access",
            headers={
                "Authorization": f"Bearer {token}",
                "X-Atlas-Service-Token": self._service_token,
            },
        )
        if response.status_code == 404:
            raise NotConfiguredError("This workspace hasn't chosen an AI model yet")
        if response.status_code in (401, 403):
            raise AccessDeniedError("You can't ask questions in this workspace")
        response.raise_for_status()
        body = response.json()
        return ModelAccess(
            Provider(body["provider"]),
            body["model"],
            body.get("baseUrl"),
            body.get("apiKey"),
            body.get("searchApiKey"),
            WorkspaceInstructions.from_json(body.get("instructions")),
        )

    def close(self) -> None:
        self._client.close()
