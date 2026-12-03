"""Traces: a span per document event, and model calls as generations."""

import httpx2
import openai
import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from atlas_ingest.config import Settings
from atlas_ingest.models import OpenAICompatibleTextModel
from tests.test_handler import CountingIngestion, MemoryLedger, delivery, handler_for

_EXPORTER = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def provider():
    installed = TracerProvider()
    installed.add_span_processor(SimpleSpanProcessor(_EXPORTER))
    trace.set_tracer_provider(installed)
    if trace.get_tracer_provider() is not installed:
        pytest.skip("another tracer provider was installed first")


@pytest.fixture
def spans():
    _EXPORTER.clear()
    return _EXPORTER


def test_each_event_is_a_consumer_span_naming_its_document(spans) -> None:
    envelope = delivery("evt-9")
    handler_for(CountingIngestion(), MemoryLedger())(envelope)

    (span,) = spans.get_finished_spans()
    assert span.name == "process document event"
    assert span.kind == trace.SpanKind.CONSUMER
    assert span.attributes["messaging.message.id"] == "evt-9"
    assert span.attributes["atlas.document.id"] == "01a23390-0749-7611-9451-da0dd7b93da0"


def test_an_extraction_call_is_a_generation_with_its_tokens(spans) -> None:
    def reply(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200,
            json={
                "id": "c1",
                "object": "chat.completion",
                "created": 0,
                "model": "llama3.2",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": '{"entities": []}'},
                    }
                ],
                "usage": {"prompt_tokens": 120, "completion_tokens": 8, "total_tokens": 128},
            },
        )

    client = openai.OpenAI(
        api_key="ollama",
        base_url="http://ollama.test/v1",
        http_client=httpx2.Client(transport=httpx2.MockTransport(reply)),
    )
    model = OpenAICompatibleTextModel(client, "llama3.2", 256, False, "ollama")

    model.complete("Extract entities.", "Alice approves travel.")

    (span,) = spans.get_finished_spans()
    assert span.name == "chat llama3.2"
    assert span.attributes["gen_ai.provider.name"] == "ollama"
    assert span.attributes["gen_ai.usage.input_tokens"] == 120
    assert span.attributes["gen_ai.usage.output_tokens"] == 8
    assert not any("Alice" in str(v) for v in span.attributes.values())


def test_langfuse_needs_a_host_and_both_keys() -> None:
    no_secret = Settings(langfuse_host="http://lf", langfuse_public_key="p", langfuse_secret_key="")
    assert no_secret.langfuse is None
    assert Settings(
        langfuse_host="http://lf", langfuse_public_key="pk", langfuse_secret_key="sk"
    ).langfuse == ("http://lf", "pk", "sk")
