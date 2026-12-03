import "server-only"

import { readToken } from "@/lib/auth/session-cookie"

import { ApiError } from "./errors"
import { GATEWAY_URL } from "./gateway"
import { traceHeaders } from "./trace-headers"

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE"
  /** Sent as JSON, or as multipart when it is FormData. */
  body?: unknown
  /** Send without the signed-in user's token (sign-in, sign-up, refresh, invite lookup). */
  anonymous?: boolean
}

/**
 * Calls the API from the server with the signed-in user's token. Throws {@link ApiError} for
 * non-2xx answers; returns undefined for 204.
 */
export async function api<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const headers: Record<string, string> = {
    ...traceHeaders(),
    Accept: "application/json",
  }
  const multipart = options.body instanceof FormData
  if (options.body !== undefined && !multipart) {
    headers["Content-Type"] = "application/json"
  }
  if (!options.anonymous) {
    const token = await readToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }
  const response = await fetch(`${GATEWAY_URL}${path}`, {
    method: options.method ?? "GET",
    headers,
    body:
      options.body === undefined
        ? undefined
        : multipart
          ? (options.body as FormData)
          : JSON.stringify(options.body),
    cache: "no-store",
  })
  if (!response.ok) {
    throw await ApiError.from(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return (await response.json()) as T
}
