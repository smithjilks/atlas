import "server-only"

import { readToken } from "@/lib/auth/session-cookie"

import { GATEWAY_URL } from "./gateway"
import { traceHeaders } from "./trace-headers"

/**
 * Posts to the gateway with the signed-in member's token and passes its server-sent events
 * straight through to the browser, which never holds the token. When the browser stops reading,
 * `signal` aborts the request to the gateway too, which stops the model. Error answers come back
 * as they are (problem+json).
 */
export async function proxyEventStream(
  path: string,
  body: unknown,
  signal: AbortSignal,
  unavailable: string
): Promise<Response> {
  const token = await readToken()
  if (!token) {
    return problem(401, "unauthenticated", "Sign in first.")
  }
  let upstream: Response
  try {
    upstream = await fetch(`${GATEWAY_URL}${path}`, {
      method: "POST",
      headers: {
        ...traceHeaders(),
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(body),
      signal,
      cache: "no-store",
    })
  } catch {
    return problem(503, "unavailable", unavailable)
  }
  if (!upstream.ok || !upstream.body) {
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("content-type") ?? "application/problem+json",
      },
    })
  }
  return new Response(upstream.body, {
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache, no-transform",
      "X-Accel-Buffering": "no",
    },
  })
}

export function problem(status: number, code: string, detail: string) {
  return Response.json(
    { type: `urn:atlas:problem:${code}`, title: code, status, detail },
    { status, headers: { "Content-Type": "application/problem+json" } }
  )
}
