// Traces: with ATLAS_TRACING_ENABLED=true the server registers an OpenTelemetry SDK, and Next.js
// then traces each request (rendering, route handlers, fetch calls to the gateway, which carry the
// trace on in a traceparent header). Spans go over OTLP/HTTP to OTEL_EXPORTER_OTLP_TRACES_ENDPOINT.
export async function register() {
  if (
    process.env.NEXT_RUNTIME === "nodejs" &&
    process.env.ATLAS_TRACING_ENABLED === "true"
  ) {
    await import("./instrumentation.node")
  }
}
