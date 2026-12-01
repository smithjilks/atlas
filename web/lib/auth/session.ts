import "server-only"

import { redirect } from "next/navigation"
import { cache } from "react"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { Permission, Session } from "@/lib/api/types"

import { readToken } from "./session-cookie"

/**
 * The signed-in user's session, checked with the API once per request (so a removed member or a
 * changed role shows up straight away). Null when signed out or the token is no longer valid.
 */
export const getSession = cache(async (): Promise<Session | null> => {
  if (!(await readToken())) {
    return null
  }
  try {
    return await api<Session>("/api/auth/session")
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return null
    }
    throw error
  }
})

/** The session, or a redirect to sign in again that comes back to `returnTo` afterwards. */
export async function requireSession(returnTo = "/"): Promise<Session> {
  const session = await getSession()
  if (!session) {
    // Clears the stale cookie on the way, or the proxy would bounce the user off the sign-in page.
    redirect(`/session/end?next=${encodeURIComponent(returnTo)}`)
  }
  return session
}

/** Session with a current tenant; users without one are sent to create or pick one first. */
export async function requireTenantSession(returnTo = "/") {
  const session = await requireSession(returnTo)
  if (!session.tenant) {
    redirect("/onboarding")
  }
  return { ...session, tenant: session.tenant }
}

export function can(session: Session, permission: Permission): boolean {
  return session.tenant?.permissions.includes(permission) ?? false
}
