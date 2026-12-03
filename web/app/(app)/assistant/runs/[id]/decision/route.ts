import { z } from "zod"

import { problem, proxyEventStream } from "@/lib/api/event-stream"

const decisionSchema = z.object({ approved: z.boolean() })

/** Approves or declines what a paused run is waiting on, and streams the rest of the run. */
export async function POST(
  request: Request,
  { params }: { params: Promise<{ id: string }> }
) {
  const id = z.uuid().safeParse((await params).id)
  const parsed = decisionSchema.safeParse(
    await request.json().catch(() => null)
  )
  if (!id.success || !parsed.success) {
    return problem(400, "invalid", "That isn't a decision on a run.")
  }
  return proxyEventStream(
    `/api/agent/runs/${id.data}/decision`,
    parsed.data,
    request.signal,
    "The assistant isn't available right now."
  )
}
