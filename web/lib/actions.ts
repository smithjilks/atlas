import "server-only"

import { redirect } from "next/navigation"

import { ApiError } from "@/lib/api/errors"

/** What a button-style server action reports back: done, or a message to show. */
export type ActionResult = { ok: true } | { ok: false; error: string }

/**
 * Runs an API call for a server action. API errors become a message for the user; an API that no
 * longer accepts the session (401) ends it.
 */
export async function attempt(
  work: () => Promise<unknown>
): Promise<ActionResult> {
  try {
    await work()
    return { ok: true }
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401) {
        redirect("/session/end")
      }
      return { ok: false, error: error.message }
    }
    throw error
  }
}
