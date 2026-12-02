/** A non-2xx answer from the API, parsed from its problem detail (RFC 9457) body. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Machine-readable reason some errors carry, e.g. LAST_ADMIN, NO_TENANT or ai_not_configured. */
    readonly reason?: string
  ) {
    super(message)
    this.name = "ApiError"
  }

  static async from(response: Response): Promise<ApiError> {
    let detail: string | undefined
    let reason: string | undefined
    try {
      const body = (await response.json()) as {
        detail?: string
        reason?: string
        type?: string
      }
      detail = body.detail
      // core sends a reason; the AI service names the problem in its type, urn:atlas:problem:<code>.
      reason = body.reason ?? body.type?.match(/^urn:atlas:problem:(.+)$/)?.[1]
    } catch {
      // Not JSON (e.g. a proxy error page); fall back to the status text.
    }
    return new ApiError(
      response.status,
      detail ?? (response.statusText || "Something went wrong"),
      reason
    )
  }
}
