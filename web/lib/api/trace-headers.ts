import { context, propagation } from "@opentelemetry/api"

/**
 * The current trace's context as headers (traceparent), so the gateway's spans join the trace
 * of the request being handled here. Empty when tracing is off.
 */
export function traceHeaders(): Record<string, string> {
  const headers: Record<string, string> = {}
  propagation.inject(context.active(), headers)
  return headers
}
