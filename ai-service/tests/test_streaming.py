"""The streamed query and chat history, over HTTP, with stand-ins for core, Qdrant and the model."""

import json
import logging

from fastapi.testclient import TestClient

from atlas_ai.answering import NOTHING_FOUND, QuestionAnswering
from atlas_ai.config import Settings
from atlas_ai.conversations import ConversationNotFoundError, RecordedTurn, Turn
from atlas_ai.main import create_app
from atlas_ai.model_access import ModelAccess, Provider
from atlas_ai.models import Completion, Failure, Message, ModelError, ModelFactory, TextDelta
from tests.fake_model import FakeModelServer
from tests.test_query import ANTHROPIC, LEAVE, Factory, FakeSettings, Retriever, Verifier

CONVERSATION = "01a23400-0000-7000-8000-000000000001"


class StreamingModel:
    """Streams a reply word by word; can fail part-way, and rewrites follow-ups on complete()."""

    def __init__(self, reply: str = "Leave is 25 days [1].", fail_after: int | None = None):
        self.reply, self.fail_after = reply, fail_after
        self.streamed: list[list[Message]] = []
        self.completed: list[list[Message]] = []

    def complete(self, system, messages) -> Completion:
        self.completed.append(messages)
        return Completion("How much annual leave do contractors get?", "claude-haiku-5-5")

    async def stream(self, system, messages):
        self.streamed.append(messages)
        words = self.reply.split(" ")
        for i, word in enumerate(words):
            if self.fail_after is not None and i == self.fail_after:
                raise ModelError(Failure.RATE_LIMITED, "Anthropic is rate limiting this key")
            yield TextDelta(word if i == len(words) - 1 else word + " ")
        yield Completion(self.reply, "claude-haiku-5-5", 120, 9)


class FakeConversations:
    def __init__(self, history: list[Message] | None = None, fail: bool = False) -> None:
        self.saved_history = history or []
        self.fail = fail
        self.turns: list[tuple[str, Turn]] = []
        self.history_requests: list[str] = []

    def history(self, token: str, conversation_id: str) -> list[Message]:
        self.history_requests.append(conversation_id)
        if conversation_id != CONVERSATION:
            raise ConversationNotFoundError("Conversation not found")
        return self.saved_history

    def record(self, token: str, turn: Turn) -> RecordedTurn:
        if self.fail:
            raise RuntimeError("core is down")
        self.turns.append((token, turn))
        return RecordedTurn(turn.conversation_id or CONVERSATION, "answer-1")


def client(model=None, conversations=None, settings=None, retriever=None):
    model = model or StreamingModel()
    conversations = conversations if conversations is not None else FakeConversations()
    retriever = retriever or Retriever([LEAVE])
    app = create_app(
        Settings(consul_enabled=False),
        QuestionAnswering(
            settings or FakeSettings(ANTHROPIC), retriever, Factory(model), conversations
        ),
        Verifier(),  # type: ignore[arg-type]
    )
    return TestClient(app), model, conversations, retriever


def stream(test_client: TestClient, body: dict, token: str = "good"):
    """Posts and parses the server-sent events: [(event, data), ...]."""
    with test_client.stream(
        "POST",
        "/api/query/stream",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
    ) as response:
        if response.headers["content-type"].startswith("application/problem+json"):
            response.read()
            return response, None
        events, name = [], None
        for line in response.iter_lines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                events.append((name, json.loads(line.removeprefix("data: "))))
        return response, events


def test_the_answer_streams_as_tokens_and_ends_with_a_citations_event() -> None:
    test_client, _, conversations, _ = client()

    with test_client:
        response, events = stream(test_client, {"question": "How much leave?"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    names = [name for name, _ in events]
    assert names[-1] == "citations"
    assert set(names[:-1]) == {"token"}
    assert len(names) > 3
    assert "".join(data["text"] for name, data in events if name == "token") == (
        "Leave is 25 days [1]."
    )
    final = events[-1][1]
    assert final["answer"] == "Leave is 25 days [1]."
    assert final["citations"][0]["filename"] == "handbook.pdf"
    assert final["citations"][0]["headingPath"] == ["Handbook", "Leave"]
    assert (final["model"], final["provider"]) == ("claude-haiku-5-5", "ANTHROPIC")
    assert (final["conversationId"], final["messageId"]) == (CONVERSATION, "answer-1")
    token, turn = conversations.turns[0]
    assert token == "good"
    assert turn.conversation_id is None
    assert (turn.question, turn.answer) == ("How much leave?", "Leave is 25 days [1].")
    assert turn.citations[0]["documentId"] == "doc-1"


def test_a_follow_up_is_rewritten_with_the_history_before_retrieval() -> None:
    history = [
        Message("user", "How much annual leave do employees get?"),
        Message("assistant", "25 days a year [1]."),
    ]
    test_client, model, conversations, retriever = client(conversations=FakeConversations(history))

    with test_client:
        _, events = stream(
            test_client, {"question": "And contractors?", "conversationId": CONVERSATION}
        )

    rewrite_prompt = model.completed[0][0].content
    assert "Member: How much annual leave do employees get?" in rewrite_prompt
    assert "Atlas: 25 days a year." in rewrite_prompt
    assert rewrite_prompt.endswith("Follow-up question: And contractors?")
    assert retriever.questions == ["How much annual leave do contractors get?"]
    assert "Question: How much annual leave do contractors get?" in model.streamed[0][0].content
    _, turn = conversations.turns[0]
    assert (turn.conversation_id, turn.question) == (CONVERSATION, "And contractors?")
    assert events[-1][1]["conversationId"] == CONVERSATION


def test_a_first_question_needs_no_rewrite() -> None:
    test_client, model, conversations, retriever = client()

    with test_client:
        stream(test_client, {"question": "How much leave?"})

    assert model.completed == []
    assert conversations.history_requests == []
    assert retriever.questions == ["How much leave?"]


def test_an_unknown_conversation_is_404_before_anything_streams() -> None:
    test_client, model, _, _ = client()

    with test_client:
        response, _ = stream(
            test_client,
            {"question": "And?", "conversationId": "01a23400-0000-7000-8000-00000000ffff"},
        )

    assert response.status_code == 404
    assert response.json()["type"] == "urn:atlas:problem:conversation_not_found"
    assert model.streamed == []


def test_a_workspace_without_a_model_is_409_before_anything_streams() -> None:
    test_client, _, _, _ = client(settings=FakeSettings(None))

    with test_client:
        response, _ = stream(test_client, {"question": "How much leave?"})

    assert response.status_code == 409
    assert response.json()["type"] == "urn:atlas:problem:ai_not_configured"


def test_a_model_failure_part_way_ends_with_an_error_event_and_saves_nothing() -> None:
    test_client, _, conversations, _ = client(model=StreamingModel(fail_after=2))

    with test_client:
        response, events = stream(test_client, {"question": "How much leave?"})

    assert response.status_code == 200
    assert [name for name, _ in events] == ["token", "token", "error"]
    assert events[-1][1]["type"] == "urn:atlas:problem:model_rate_limited"
    assert events[-1][1]["status"] == 429
    assert conversations.turns == []


def test_nothing_found_streams_i_dont_know_without_calling_the_model() -> None:
    test_client, model, conversations, _ = client(retriever=Retriever([]))

    with test_client:
        _, events = stream(test_client, {"question": "What is the wifi password?"})

    assert [name for name, _ in events] == ["token", "citations"]
    assert events[0][1]["text"] == NOTHING_FOUND
    assert events[-1][1]["citations"] == []
    assert model.streamed == []
    assert conversations.turns[0][1].answer == NOTHING_FOUND


def test_an_answer_still_arrives_when_saving_it_fails() -> None:
    test_client, _, _, _ = client(conversations=FakeConversations(fail=True))

    with test_client:
        _, events = stream(test_client, {"question": "How much leave?"})

    final = events[-1]
    assert final[0] == "citations"
    assert final[1]["answer"] == "Leave is 25 days [1]."
    assert final[1]["messageId"] is None


def test_time_to_first_token_is_logged(caplog) -> None:
    test_client, _, _, _ = client()

    with caplog.at_level(logging.INFO, logger="atlas_ai.answering"), test_client:
        stream(test_client, {"question": "How much leave?"})

    first = [r.getMessage() for r in caplog.records if r.getMessage().startswith("First token")]
    assert len(first) == 1
    milliseconds = float(first[0].split()[3])
    assert milliseconds < 1000
    answered = next(r.getMessage() for r in caplog.records if "Answered for" in r.getMessage())
    assert "first token" in answered


def test_streaming_needs_a_signed_in_member() -> None:
    test_client, _, _, _ = client()

    with test_client:
        response, _ = stream(test_client, {"question": "How much leave?"}, token="nope")

    assert response.status_code == 401


def test_through_the_real_adapter_and_the_stand_in_model_server() -> None:
    server = FakeModelServer().start()
    try:
        access = ModelAccess(Provider.OLLAMA, "stand-in", server.url, None)
        conversations = FakeConversations()
        app = create_app(
            Settings(consul_enabled=False),
            QuestionAnswering(
                FakeSettings(access),
                Retriever([LEAVE]),
                ModelFactory(512, 5, frozenset({"127.0.0.1"})),
                conversations,
            ),
            Verifier(),  # type: ignore[arg-type]
        )

        with TestClient(app) as test_client:
            _, events = stream(test_client, {"question": "How much leave?"})

        assert events[-1][0] == "citations"
        assert [name for name, _ in events[:-1]] == ["token"] * (len(events) - 1)
        assert events[-1][1]["answer"] == "According to the documents: Leave is 25 days. [1]"
        assert server.requests[-1]["body"]["stream"] is True
        assert conversations.turns[0][1].model == "stand-in"
    finally:
        server.stop()
