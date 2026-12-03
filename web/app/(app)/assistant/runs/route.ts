import { z } from "zod"

import { problem, proxyEventStream } from "@/lib/api/event-stream"

const runSchema = z.object({ question: z.string().trim().min(1).max(2000) })

/** Starts an assistant run, streamed to the browser as it works (see proxyEventStream). */
export async function POST(request: Request) {
  const parsed = runSchema.safeParse(await request.json().catch(() => null))
  if (!parsed.success) {
    return problem(400, "invalid", "Questions are 1 to 2,000 characters.")
  }
  return proxyEventStream(
    "/api/agent/runs",
    parsed.data,
    request.signal,
    "The assistant isn't available right now."
  )
}
