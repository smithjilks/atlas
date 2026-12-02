import { z } from "zod"

import { GATEWAY_URL } from "@/lib/api/gateway"
import { readToken } from "@/lib/auth/session-cookie"

const questionSchema = z.object({
  question: z.string().trim().min(1).max(2000),
  conversationId: z.uuid().optional(),
})

/**
 * Streams an answer from the AI service to the browser. The browser never holds the API token, so
 * it posts here; this handler adds the token from the session cookie and passes the gateway's
 * server-sent events straight through. When the browser stops reading (the Stop button), the
 * request to the gateway is aborted too, which stops the model.
 */
export async function POST(request: Request) {
  const token = await readToken()
  if (!token) {
    return problem(401, "unauthenticated", "Sign in to ask questions.")
  }
  const parsed = questionSchema.safeParse(
    await request.json().catch(() => null)
  )
  if (!parsed.success) {
    return problem(400, "invalid", "Questions are 1 to 2,000 characters.")
  }

  let upstream: Response
  try {
    upstream = await fetch(`${GATEWAY_URL}/api/query/stream`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
        Accept: "text/event-stream",
      },
      body: JSON.stringify(parsed.data),
      signal: request.signal,
      cache: "no-store",
    })
  } catch {
    return problem(
      503,
      "unavailable",
      "Atlas can't answer questions right now."
    )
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

function problem(status: number, code: string, detail: string) {
  return Response.json(
    { type: `urn:atlas:problem:${code}`, title: code, status, detail },
    { status, headers: { "Content-Type": "application/problem+json" } }
  )
}
