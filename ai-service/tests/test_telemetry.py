"""Traces: spans for requests and model calls, and where they're sent."""

import base64

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from atlas_ai.auth import UnauthenticatedError
from atlas_ai.config import Settings
from atlas_ai.main import create_app
from atlas_ai.models import AnthropicChatModel, Message, ModelError, OpenAICompatibleChatModel
from atlas_ai.telemetry import LangfuseSettings, generation
from tests.fake_model import REJECTED_KEY, FakeModelServer

TRACE_ID = "4bf92f3577b34da6a3ce929d0e0e4736"
PARENT_ID = "00f067aa0ba902b7"

_EXPORTER = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def provider():
    # The global provider can be set once per process; spans from other tests land here too.
    installed = TracerProvider()
    installed.add_span_processor(SimpleSpanProcessor(_EXPORTER))
    trace.set_tracer_provider(installed)
    if trace.get_tracer_provider() is not installed:
        pytest.skip("another tracer provider was installed first")
    return installed


@pytest.fixture
def spans():
    _EXPORTER.clear()
    return _EXPORTER


@pytest.fixture(scope="module")
def server():
    fake = FakeModelServer().start()
    yield fake
    fake.stop()


class Rejecting:
    def verify(self, authorization):
        raise UnauthenticatedError("no token")


def test_a_request_continues_the_callers_trace(spans) -> None:
    client = TestClient(create_app(Settings(consul_enabled=False), verifier=Rejecting()))

    client.post(
        "/api/query",
        json={"question": "How long is leave?"},
        headers={"traceparent": f"00-{TRACE_ID}-{PARENT_ID}-01"},
    )

    server_spans = [s for s in spans.get_finished_spans() if s.kind == trace.SpanKind.SERVER]
    assert server_spans
    assert format(server_spans[0].context.trace_id, "032x") == TRACE_ID
    assert format(server_spans[0].parent.span_id, "016x") == PARENT_ID


def test_health_checks_are_not_traced(spans) -> None:
    TestClient(create_app(Settings(consul_enabled=False))).get("/health")
    assert spans.get_finished_spans() == ()


def test_an_openai_compatible_call_is_a_generation_with_its_tokens(server, spans) -> None:
    model = OpenAICompatibleChatModel("DeepSeek", f"{server.url}/v1", "sk-test", "stand-in", 64, 5)

    model.complete("Answer briefly.", [Message("user", "How long is leave?")])

    (span,) = [s for s in spans.get_finished_spans() if s.name == "chat stand-in"]
    assert span.kind == trace.SpanKind.CLIENT
    assert span.attributes["gen_ai.provider.name"] == "deepseek"
    assert span.attributes["gen_ai.request.model"] == "stand-in"
    assert span.attributes["gen_ai.usage.input_tokens"] > 0
    assert span.attributes["gen_ai.usage.output_tokens"] > 0
    # Metadata only: nothing of the question or answer.
    assert not any("leave" in str(v).lower() for v in span.attributes.values())


def test_an_anthropic_call_is_traced_once_by_the_sdk(server, spans) -> None:
    model = AnthropicChatModel("sk-ant-test", "claude-haiku-5-5", 64, 5, base_url=server.url)

    model.complete("Answer briefly.", [Message("user", "How long is leave?")])

    (span,) = [s for s in spans.get_finished_spans() if "gen_ai.operation.name" in s.attributes]
    assert span.attributes["gen_ai.provider.name"] == "anthropic"
    assert span.attributes["gen_ai.usage.output_tokens"] > 0
    assert not any("leave" in str(v).lower() for v in span.attributes.values())


def test_a_failed_call_is_an_error_span(server, spans) -> None:
    model = OpenAICompatibleChatModel("OpenAI", f"{server.url}/v1", REJECTED_KEY, "stand-in", 64, 5)

    with pytest.raises(ModelError):
        model.complete("Answer briefly.", [Message("user", "Hi")])

    (span,) = [s for s in spans.get_finished_spans() if s.name == "chat stand-in"]
    assert span.status.status_code == trace.StatusCode.ERROR
    assert span.attributes["error.type"] == "AuthenticationError"


def test_a_stopped_stream_is_marked_stopped_not_failed(spans) -> None:
    span = generation("ollama", "llama")
    span.stop()

    (finished,) = spans.get_finished_spans()
    assert finished.attributes["atlas.stopped"] is True
    assert finished.status.status_code == trace.StatusCode.UNSET


def test_langfuse_is_used_only_with_a_host_and_both_keys() -> None:
    assert (
        Settings(
            langfuse_host="http://langfuse:3000", langfuse_public_key="pk", langfuse_secret_key=""
        ).langfuse
        is None
    )
    langfuse = Settings(
        langfuse_host="http://langfuse:3000", langfuse_public_key="pk", langfuse_secret_key="sk"
    ).langfuse
    assert langfuse == LangfuseSettings("http://langfuse:3000", "pk", "sk")
    headers = langfuse.headers()
    assert base64.b64decode(headers["Authorization"].removeprefix("Basic ")) == b"pk:sk"
    assert headers["x-langfuse-ingestion-version"] == "4"
