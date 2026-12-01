import { GATEWAY_URL } from "@/lib/api/gateway"

import type { Tokens } from "./cookies"

/** Refresh this long before the access token expires, so a request never starts with a dying token. */
const REFRESH_MARGIN_MS = 60_000

export type RefreshOutcome =
  | { kind: "refreshed"; tokens: Tokens }
  /** The refresh token is no longer accepted: the user signs in again. */
  | { kind: "rejected" }
  /** The API couldn't be reached; keep the cookies and let the page report the error. */
  | { kind: "unavailable" }

/** Swaps the refresh token for the next one and a new access token. */
export async function refreshTokens(
  refreshToken: string
): Promise<RefreshOutcome> {
  try {
    const response = await fetch(`${GATEWAY_URL}/api/auth/refresh`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify({ refreshToken }),
      cache: "no-store",
    })
    if (response.ok) {
      return { kind: "refreshed", tokens: (await response.json()) as Tokens }
    }
    return response.status === 400 || response.status === 401
      ? { kind: "rejected" }
      : { kind: "unavailable" }
  } catch {
    return { kind: "unavailable" }
  }
}

/** Ends the sign-in session on the API. Best effort: signing out locally never fails. */
export async function revokeRefreshToken(refreshToken: string) {
  try {
    await fetch(`${GATEWAY_URL}/api/auth/sign-out`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refreshToken }),
      cache: "no-store",
    })
  } catch {
    // The session ends on its own when its tokens expire.
  }
}

/**
 * Whether an access token is missing or about to expire. Reads the token's `exp` claim without
 * checking the signature: this only decides when to refresh; the API verifies every token.
 */
export function needsRefresh(
  accessToken: string | undefined,
  now = Date.now()
) {
  if (!accessToken) {
    return true
  }
  try {
    const payload = accessToken
      .split(".")[1]
      .replace(/-/g, "+")
      .replace(/_/g, "/")
    const { exp } = JSON.parse(atob(payload)) as { exp?: number }
    return typeof exp !== "number" || exp * 1000 - now < REFRESH_MARGIN_MS
  } catch {
    return true
  }
}
