/** Problems the person asking can act on (or pass on to an admin), from the API's error answers. */
export type AskProblem =
  | "not_configured"
  | "key_rejected"
  | "model_not_found"
  | "busy"
  | "unavailable"
  | "refused"
  | "invalid"
  | "not_found"
  | "blocked"
  | "failed"

/** Problems only an admin can fix in Settings. */
export const SETTINGS_PROBLEMS: AskProblem[] = [
  "not_configured",
  "key_rejected",
  "model_not_found",
]

/**
 * A message for the API's problem (its `urn:atlas:problem:<code>` type, or just a status), as an
 * error response or as a stream's error event.
 */
export function describeProblem(
  status: number,
  code?: string,
  detail?: string
): { problem: AskProblem; message: string } {
  switch (code) {
    case "ai_not_configured":
      return {
        problem: "not_configured",
        message: "This workspace hasn't chosen an AI model yet.",
      }
    case "model_key_rejected":
      return {
        problem: "key_rejected",
        message: "The model provider rejected this workspace's API key.",
      }
    case "model_not_found":
      return {
        problem: "model_not_found",
        message:
          "The model provider doesn't have the model this workspace uses.",
      }
    case "model_rate_limited":
      return {
        problem: "busy",
        message:
          "The model provider is limiting this workspace's requests. Try again in a minute.",
      }
    case "model_refused":
      return {
        problem: "refused",
        message: "The model declined to answer that question.",
      }
    case "model_unreachable":
      return {
        problem: "unavailable",
        message: "Atlas couldn't reach the model provider. Try again shortly.",
      }
    case "blocked_by_guard":
      return {
        problem: "blocked",
        message:
          detail ??
          "This looks like an attempt to change how Atlas works, so it wasn't answered.",
      }
    case "conversation_not_found":
      return {
        problem: "not_found",
        message: "That conversation no longer exists. Start a new one.",
      }
  }
  if (status === 429) {
    return {
      problem: "busy",
      message: "You're asking faster than Atlas allows. Wait a few seconds.",
    }
  }
  if (status === 400 || status === 422) {
    return { problem: "invalid", message: detail ?? "Check your question." }
  }
  if (status >= 500) {
    return {
      problem: "unavailable",
      message: "Atlas can't answer questions right now. Try again shortly.",
    }
  }
  return { problem: "failed", message: detail ?? "Something went wrong." }
}

/** The code in a problem's type, `urn:atlas:problem:<code>`. */
export function problemCode(type: unknown): string | undefined {
  return typeof type === "string"
    ? type.match(/^urn:atlas:problem:(.+)$/)?.[1]
    : undefined
}
