import "server-only"

import { cookies } from "next/headers"

import { SESSION_COOKIE } from "./session-cookie-name"

/*
 * The API token lives only in an httpOnly cookie: the browser sends it to the web server, never
 * to the API, and page scripts can't read it. The cookie expires with the token.
 */

export async function readToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value
}

/** Stores a token. Only callable from server actions and route handlers. */
export async function storeToken(token: string, expiresAt: string | undefined) {
  ;(await cookies()).set(SESSION_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    expires: expiresAt ? new Date(expiresAt) : undefined,
  })
}

export async function clearToken() {
  ;(await cookies()).delete(SESSION_COOKIE)
}
