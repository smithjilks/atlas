import "server-only"

import { cookies } from "next/headers"

import type { Session } from "@/lib/api/types"

import {
  deleteTokens,
  REFRESH_COOKIE,
  SESSION_COOKIE,
  writeTokens,
} from "./cookies"
import { revokeRefreshToken } from "./refresh"

export async function readToken(): Promise<string | undefined> {
  return (await cookies()).get(SESSION_COOKIE)?.value || undefined
}

/** Stores the tokens of a sign-in, refresh or tenant switch. Only callable from server actions and route handlers. */
export async function storeSession(session: Session) {
  writeTokens(await cookies(), session)
}

/** Signs out: ends the sign-in on the API, so its refresh token stops working, and drops the cookies. */
export async function endSession() {
  const jar = await cookies()
  const refreshToken = jar.get(REFRESH_COOKIE)?.value
  if (refreshToken) {
    await revokeRefreshToken(refreshToken)
  }
  deleteTokens(jar)
}
