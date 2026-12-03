"""Traces: OpenTelemetry spans for requests, the answering pipeline and model calls.

Off unless ``ATLAS_TRACING_ENABLED`` is true. Then every span goes over OTLP/HTTP to
``OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`` (Jaeger locally, a collector in Kubernetes), and, when
Langfuse keys are set, to Langfuse too, which shows model calls with their tokens and timings.

FastAPI and the Anthropic SDK create their spans through the global tracer provider set here:
a server span per request (continuing the gateway's trace from its ``traceparent`` header), and
a ``chat`` span per Anthropic call with the GenAI semantic conventions (model, tokens). Calls to
OpenAI-compatible providers get the same kind of span from :func:`generation`, and calls to core
over httpx carry the trace on.

Spans hold metadata only: model names, token counts, timings and Atlas's own attributes, never
questions, documents or answers.
"""

import base64
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

logger = logging.getLogger(__name__)

_TRACER = "atlas_ai"
LANGFUSE_TRACES_PATH = "/api/public/otel/v1/traces"


@dataclass(frozen=True)
class LangfuseSettings:
    host: str
    public_key: str
    secret_key: str

    def headers(self) -> dict[str, str]:
        token = base64.b64encode(f"{self.public_key}:{self.secret_key}".encode()).decode()
        # Version 4 ingestion makes spans visible at once instead of after a batch delay.
        return {"Authorization": f"Basic {token}", "x-langfuse-ingestion-version": "4"}


def configure(
    service_name: str,
    environment: str,
    endpoint: str | None = None,
    langfuse: LangfuseSettings | None = None,
):
    """Installs the global tracer provider and returns it (to shut down on exit)."""
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": service_name, "deployment.environment.name": environment}
        )
    )
    # With no endpoint the exporter reads OTEL_EXPORTER_OTLP_TRACES_ENDPOINT (or its default).
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    if langfuse is not None:
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint=langfuse.host.rstrip("/") + LANGFUSE_TRACES_PATH,
                    headers=langfuse.headers(),
                )
            )
        )
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()
    logger.info(
        "Tracing to %s%s", endpoint or "the OTLP endpoint", ", and to Langfuse" if langfuse else ""
    )
    return provider


def tracer() -> trace.Tracer:
    return trace.get_tracer(_TRACER)


@contextmanager
def span(name: str, **attributes) -> Iterator[Span]:
    """A span for one step of Atlas's own work, current while the block runs."""
    with tracer().start_as_current_span(
        name, attributes={k: v for k, v in attributes.items() if v is not None}
    ) as current:
        yield current


class Generation:
    """A model call's span, following the OpenTelemetry GenAI conventions so trace viewers (and
    Langfuse) show it as a generation with its model and tokens. Not made current: a streamed
    call's span outlives the code that started it, and nothing runs inside it."""

    def __init__(self, provider: str, model: str, operation: str = "chat") -> None:
        self._span = tracer().start_span(
            f"{operation} {model}",
            kind=SpanKind.CLIENT,
            attributes={
                "gen_ai.operation.name": operation,
                "gen_ai.provider.name": provider,
                "gen_ai.request.model": model,
            },
        )

    def finish(
        self, model: str | None, input_tokens: int | None, output_tokens: int | None
    ) -> None:
        if model:
            self._span.set_attribute("gen_ai.response.model", model)
        if input_tokens is not None:
            self._span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
        if output_tokens is not None:
            self._span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
        self._span.end()

    def stop(self) -> None:
        """The caller stopped reading a streamed answer before it ended."""
        self._span.set_attribute("atlas.stopped", True)
        self._span.end()

    def fail(self, error: BaseException) -> None:
        self._span.set_attribute("error.type", type(error).__name__)
        self._span.set_status(Status(StatusCode.ERROR, str(error)))
        self._span.end()


def generation(provider: str, model: str, operation: str = "chat") -> Generation:
    return Generation(provider, model, operation)
