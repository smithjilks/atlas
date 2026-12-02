"""Conversations live in core. The AI service reads recent history to understand a follow-up and
saves each finished turn, always as the member whose token it forwards."""

from dataclasses import dataclass, field
from typing import Protocol

import httpx2 as httpx

from atlas_ai.models import Message


class ConversationNotFoundError(Exception):
    """No such conversation for this member (someone else's looks the same)."""


@dataclass(frozen=True)
class Turn:
    conversation_id: str | None
    question: str
    answer: str
    citations: list[dict] = field(default_factory=list)
    model: str | None = None
    provider: str | None = None


@dataclass(frozen=True)
class RecordedTurn:
    conversation_id: str
    answer_id: str


class Conversations(Protocol):
    def history(self, token: str, conversation_id: str) -> list[Message]: ...

    def record(self, token: str, turn: Turn) -> RecordedTurn: ...


class CoreConversations:
    def __init__(
        self, core_url: str, service_token: str, history_length: int = 6, timeout: float = 5.0
    ) -> None:
        self._client = httpx.Client(base_url=core_url, timeout=timeout)
        self._service_token = service_token
        self._history_length = history_length

    def history(self, token: str, conversation_id: str) -> list[Message]:
        response = self._client.get(
            f"/internal/conversations/{conversation_id}/history",
            params={"limit": self._history_length},
            headers=self._headers(token),
        )
        if response.status_code == 404:
            raise ConversationNotFoundError("Conversation not found")
        response.raise_for_status()
        return [
            Message("user" if m["role"] == "USER" else "assistant", m["content"])
            for m in response.json()
        ]

    def record(self, token: str, turn: Turn) -> RecordedTurn:
        response = self._client.post(
            "/internal/conversations/turns",
            json={
                "conversationId": turn.conversation_id,
                "question": turn.question,
                "answer": turn.answer,
                "citations": turn.citations,
                "model": turn.model,
                "provider": turn.provider,
            },
            headers=self._headers(token),
        )
        if response.status_code == 404:
            raise ConversationNotFoundError("Conversation not found")
        response.raise_for_status()
        body = response.json()
        return RecordedTurn(body["conversationId"], body["answerId"])

    def _headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "X-Atlas-Service-Token": self._service_token}

    def close(self) -> None:
        self._client.close()
