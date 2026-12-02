"""A stand-in model server for tests and the end-to-end suite: it speaks both Anthropic's Messages
API (/v1/messages) and the OpenAI-compatible chat API (/v1/chat/completions) that OpenAI, DeepSeek
and Ollama serve. It answers from the first excerpt in the prompt and cites it as [1], so the
whole pipeline can run without a real model or key.

    uv run python -m tests.fake_model --port 11435   # then point a workspace's Ollama at it
"""

import argparse
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REJECTED_KEY = "sk-rejected"
_EXCERPT = re.compile(r'<excerpt number="1" source="[^"]*">\n(.*?)\n</excerpt>', re.S)


def answer_for(prompt: str) -> str:
    match = _EXCERPT.search(prompt)
    if not match:
        return "I don't know."
    first_sentence = re.split(r"(?<=[.!?])\s", " ".join(match.group(1).split()))[0]
    return f"According to the documents: {first_sentence} [1]"


class FakeModelServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.requests: list[dict] = []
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
                if self.path.endswith("/messages"):
                    prompt = body["messages"][-1]["content"]
                    return self._send(200, _anthropic(body["model"], answer_for(prompt)))
                if self.path.endswith("/chat/completions"):
                    prompt = body["messages"][-1]["content"]
                    return self._send(200, _openai(body["model"], answer_for(prompt)))
                self._send(404, {"error": "unknown path"})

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
    args = parser.parse_args()
    fake = FakeModelServer(args.host, args.port)
    print(f"Fake model server on {fake.url}", flush=True)
    fake._httpd.serve_forever()
