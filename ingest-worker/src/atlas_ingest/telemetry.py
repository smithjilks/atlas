"""Traces: an OpenTelemetry span per document event, with its steps and model calls inside.

Off unless ``ATLAS_TRACING_ENABLED`` is true; then spans go over OTLP/HTTP to
``OTEL_EXPORTER_OTLP_TRACES_ENDPOINT``, and to Langfuse as well when its keys are set (entity
extraction calls the workspace's model). An event's trace starts here: the upload's trace ends
at core, since Debezium relays the outbox without a trace context. The Anthropic SDK traces its
own calls; OpenAI-compatible calls get a span from :func:`generation`. Spans hold metadata only.
"""

import base64
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import Span, SpanKind

logger = logging.getLogger(__name__)

LANGFUSE_TRACES_PATH = "/api/public/otel/v1/traces"


def configure(
    service_name: str,
    environment: str,
    endpoint: str | None = None,
    langfuse: tuple[str, str, str] | None = None,
):
    """Installs the global tracer provider and returns it. ``langfuse`` is (host, public key,
    secret key)."""
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create(
            {"service.name": service_name, "deployment.environment.name": environment}
        )
    )
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    if langfuse is not None:
        host, public_key, secret_key = langfuse
        token = base64.b64encode(f"{public_key}:{secret_key}".encode()).decode()
        provider.add_span_processor(
            BatchSpanProcessor(
                OTLPSpanExporter(
                    endpoint=host.rstrip("/") + LANGFUSE_TRACES_PATH,
                    headers={
                        "Authorization": f"Basic {token}",
                        "x-langfuse-ingestion-version": "4",
                    },
                )
            )
        )
    trace.set_tracer_provider(provider)
    logger.info("Tracing to %s", endpoint or "the OTLP endpoint")
    return provider


def tracer() -> trace.Tracer:
    return trace.get_tracer("atlas_ingest")


@contextmanager
def span(name: str, kind: SpanKind = SpanKind.INTERNAL, **attributes) -> Iterator[Span]:
    with tracer().start_as_current_span(
        name, kind=kind, attributes={k: v for k, v in attributes.items() if v is not None}
    ) as current:
        yield current


@contextmanager
def generation(provider: str, model: str) -> Iterator[Span]:
    """A model call's span with the GenAI conventions; set its usage on the yielded span."""
    with tracer().start_as_current_span(
        f"chat {model}",
        kind=SpanKind.CLIENT,
        attributes={
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": provider,
            "gen_ai.request.model": model,
        },
        record_exception=True,
        set_status_on_exception=True,
    ) as current:
        yield current


def usage(span: Span, model: str | None, input_tokens: int | None, output_tokens: int | None):
    if model:
        span.set_attribute("gen_ai.response.model", model)
    if input_tokens is not None:
        span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
    if output_tokens is not None:
        span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
