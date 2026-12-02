"""The client for core's conversation endpoints, against a stand-in core."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from atlas_ai.conversations import ConversationNotFoundError, CoreConversations, Turn
from atlas_ai.models import Message

KNOWN = "01a23400-0000-7000-8000-000000000001"


@pytest.fixture
def core():
    requests: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:
            pass

        def do_GET(self) -> None:
            requests.append({"path": self.path, "headers": dict(self.headers)})
            if self.path.startswith(f"/internal/conversations/{KNOWN}/history"):
                return self._send(
                    200,
                    [
                        {"role": "USER", "content": "How much leave?"},
                        {"role": "ASSISTANT", "content": "25 days [1]."},
                    ],
                )
            self._send(404, {"reason": "CONVERSATION_NOT_FOUND"})

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
            if body["conversationId"] not in (None, KNOWN):
                return self._send(404, {"reason": "CONVERSATION_NOT_FOUND"})
            self._send(
                201,
                {
                    "conversationId": body["conversationId"] or KNOWN,
                    "questionId": "q",
                    "answerId": "a",
                },
            )

        def _send(self, status: int, payload) -> None:
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}", requests
    server.shutdown()
    server.server_close()


def test_history_comes_back_as_model_messages_with_both_tokens_sent(core) -> None:
    url, requests = core
    conversations = CoreConversations(url, "service-secret", history_length=4)

    history = conversations.history("member-token", KNOWN)

    assert history == [
        Message("user", "How much leave?"),
        Message("assistant", "25 days [1]."),
    ]
    sent = requests[-1]
    assert sent["path"].endswith("/history?limit=4")
    assert sent["headers"]["Authorization"] == "Bearer member-token"
    assert sent["headers"]["X-Atlas-Service-Token"] == "service-secret"


def test_recording_a_turn_returns_where_it_was_saved(core) -> None:
    url, requests = core
    conversations = CoreConversations(url, "service-secret")
    turn = Turn(None, "How much leave?", "25 days [1].", [{"number": 1}], "m", "OLLAMA")

    recorded = conversations.record("member-token", turn)

    assert (recorded.conversation_id, recorded.answer_id) == (KNOWN, "a")
    assert requests[-1]["body"] == {
        "conversationId": None,
        "question": "How much leave?",
        "answer": "25 days [1].",
        "citations": [{"number": 1}],
        "model": "m",
        "provider": "OLLAMA",
    }


def test_someone_elses_or_a_missing_conversation_is_not_found(core) -> None:
    url, _ = core
    conversations = CoreConversations(url, "service-secret")
    other = "01a23400-0000-7000-8000-00000000ffff"

    with pytest.raises(ConversationNotFoundError):
        conversations.history("member-token", other)
    with pytest.raises(ConversationNotFoundError):
        conversations.record("member-token", Turn(other, "q", "a"))
