/** A non-2xx answer from the API, parsed from its problem detail (RFC 9457) body. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
    /** Machine-readable reason some errors carry, e.g. LAST_ADMIN or NO_TENANT. */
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
      }
      detail = body.detail
      reason = body.reason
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
