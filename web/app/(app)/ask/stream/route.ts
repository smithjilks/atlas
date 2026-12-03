import { z } from "zod"

import { problem, proxyEventStream } from "@/lib/api/event-stream"

const questionSchema = z.object({
  question: z.string().trim().min(1).max(2000),
  conversationId: z.uuid().optional(),
})

/** Streams an answer from the AI service to the browser (see proxyEventStream). */
export async function POST(request: Request) {
  const parsed = questionSchema.safeParse(
    await request.json().catch(() => null)
  )
  if (!parsed.success) {
    return problem(400, "invalid", "Questions are 1 to 2,000 characters.")
  }
  return proxyEventStream(
    "/api/query/stream",
    parsed.data,
    request.signal,
    "Atlas can't answer questions right now."
  )
}
