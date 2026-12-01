/*
 * The session lives in two httpOnly cookies, which page scripts can't read and the browser only
 * sends to this web server, never to the API:
 *   atlas_session  the short-lived access token, expiring with it
 *   atlas_refresh  the single-use refresh token that gets the next access token
 * Both are written by server actions, route handlers and the proxy, through these helpers.
 */

export const SESSION_COOKIE = "atlas_session"
export const REFRESH_COOKIE = "atlas_refresh"

/** Token fields of the API's session response. */
export type Tokens = {
  accessToken?: string
  expiresAt?: string
  refreshToken?: string
  refreshTokenExpiresAt?: string
}

type CookieOptions = {
  httpOnly: boolean
  secure: boolean
  sameSite: "lax"
  path: string
  expires?: Date
}

/** The cookie stores of `cookies()` (server actions, route handlers) and `NextResponse` (proxy). */
type CookieJar = {
  set(name: string, value: string, options: CookieOptions): unknown
  delete(name: string): unknown
}

function options(expiresAt: string | undefined): CookieOptions {
  return {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    expires: expiresAt ? new Date(expiresAt) : undefined,
  }
}

/** Stores the tokens a response carries. A response without a refresh token keeps the current one. */
export function writeTokens(jar: CookieJar, tokens: Tokens) {
  if (tokens.accessToken) {
    jar.set(SESSION_COOKIE, tokens.accessToken, options(tokens.expiresAt))
  }
  if (tokens.refreshToken) {
    jar.set(
      REFRESH_COOKIE,
      tokens.refreshToken,
      options(tokens.refreshTokenExpiresAt)
    )
  }
}

export function deleteTokens(jar: CookieJar) {
  jar.delete(SESSION_COOKIE)
  jar.delete(REFRESH_COOKIE)
}
