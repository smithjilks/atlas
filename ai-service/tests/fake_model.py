"""A stand-in model server for tests and the end-to-end suite: it speaks both Anthropic's Messages
API (/v1/messages) and the OpenAI-compatible chat API (/v1/chat/completions) that OpenAI, DeepSeek
and Ollama serve, streamed or not. It answers from the first excerpt in the prompt and cites it as
[1], so the whole pipeline can run without a real model or key. Asked to rewrite a follow-up, it
joins the previous question to the follow-up.

    uv run python -m tests.fake_model --port 11435   # then point a workspace's Ollama at it
    uv run python -m tests.fake_model --token-delay 0.05   # stream slowly, to try the stop button
"""

import argparse
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REJECTED_KEY = "sk-rejected"
REFUSING_MODEL = "refusing-model"
_FOLLOW_UP = re.compile(r"Follow-up question: (.*)\Z", re.S)
_LAST_MEMBER_QUESTION = re.compile(r"^Member: (.*)$", re.M)
_EXCERPT = re.compile(r'<excerpt number="1" source="[^"]*">\n(.*?)\n</excerpt>', re.S)


def answer_for(prompt: str) -> str:
    follow_up = _FOLLOW_UP.search(prompt)
    if follow_up:
        earlier = _LAST_MEMBER_QUESTION.findall(prompt)
        return f"{earlier[-1]} {follow_up.group(1).strip()}" if earlier else follow_up.group(1)
    match = _EXCERPT.search(prompt)
    if not match:
        return "I don't know."
    first_sentence = re.split(r"(?<=[.!?])\s", " ".join(match.group(1).split()))[0]
    return f"According to the documents: {first_sentence} [1]"


class FakeModelServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, token_delay: float = 0.0) -> None:
        self.requests: list[dict] = []
        self.token_delay = token_delay
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # keep test output quiet
                pass

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
                key = self.headers.get("x-api-key") or self.headers.get("authorization", "")
                server.requests.append({"path": self.path, "body": body, "key": key})
                if REJECTED_KEY in key:
                    return self._send(401, {"error": {"type": "authentication_error"}})
                if body.get("model") == "missing-model":
                    return self._send(404, {"error": {"type": "not_found_error"}})
                prompt = body["messages"][-1]["content"]
                text, model = answer_for(prompt), body["model"]
                if self.path.endswith("/messages"):
                    if body.get("stream"):
                        return self._stream(_anthropic_events(model, text))
                    return self._send(200, _anthropic(model, text))
                if self.path.endswith("/chat/completions"):
                    if body.get("stream"):
                        return self._stream(_openai_events(model, text))
                    return self._send(200, _openai(model, text))
                self._send(404, {"error": "unknown path"})

            def _stream(self, events) -> None:
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                try:
                    for name, data in events:
                        prefix = f"event: {name}\n" if name else ""
                        payload = data if isinstance(data, str) else json.dumps(data)
                        self.wfile.write(f"{prefix}data: {payload}\n\n".encode())
                        self.wfile.flush()
                        if name in ("content_block_delta", None) and server.token_delay:
                            time.sleep(server.token_delay)
                except (BrokenPipeError, ConnectionResetError):
                    server.requests[-1]["closed_early"] = True

            def _send(self, status: int, payload: dict) -> None:
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self._httpd = ThreadingHTTPServer((host, port), Handler)
        self.port = self._httpd.server_address[1]
        self.url = f"http://{host}:{self.port}"

    def start(self) -> "FakeModelServer":
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def _anthropic(model: str, text: str) -> dict:
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 100, "output_tokens": 20},
    }


def _tokens(text: str) -> list[str]:
    """Words with their following space, so the pieces join back to the text."""
    return re.findall(r"\S+\s*", text) or [text]


def _anthropic_events(model: str, text: str):
    refusing = model == REFUSING_MODEL
    yield (
        "message_start",
        {
            "type": "message_start",
            "message": {
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": model,
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 100, "output_tokens": 1},
            },
        },
    )
    yield (
        "content_block_start",
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    )
    for token in _tokens("I can't" if refusing else text):
        yield (
            "content_block_delta",
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": token},
            },
        )
    yield ("content_block_stop", {"type": "content_block_stop", "index": 0})
    yield (
        "message_delta",
        {
            "type": "message_delta",
            "delta": {"stop_reason": "refusal" if refusing else "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 20},
        },
    )
    yield ("message_stop", {"type": "message_stop"})


def _openai_events(model: str, text: str):
    def chunk(delta: dict, finish: str | None) -> dict:
        return {
            "id": "chatcmpl-fake",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        }

    for i, token in enumerate(_tokens(text)):
        yield (
            None,
            chunk({"role": "assistant", "content": token} if i == 0 else {"content": token}, None),
        )
    yield None, chunk({}, "content_filter" if model == REFUSING_MODEL else "stop")
    yield (
        None,
        {
            "id": "chatcmpl-fake",
            "object": "chat.completion.chunk",
            "created": 0,
            "model": model,
            "choices": [],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        },
    )
    yield None, "[DONE]"


def _openai(model: str, text: str) -> dict:
    return {
        "id": "chatcmpl-fake",
        "object": "chat.completion",
        "created": 0,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=11435)
    parser.add_argument("--token-delay", type=float, default=0.0, help="seconds between tokens")
    args = parser.parse_args()
    fake = FakeModelServer(args.host, args.port, args.token_delay)
    print(f"Fake model server on {fake.url}", flush=True)
    fake._httpd.serve_forever()
