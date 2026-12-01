import { NextResponse, type NextRequest } from "next/server"

import { SESSION_COOKIE } from "@/lib/auth/session-cookie-name"
import { safeReturnPath } from "@/lib/forms"

/**
 * Ends a session the API no longer accepts (expired token, removed member) and sends the user to
 * sign in. Pages can't delete cookies while rendering, so they redirect here; without it the
 * proxy would see the stale cookie and bounce the user away from the sign-in page.
 */
export function GET(request: NextRequest) {
  const next = safeReturnPath(request.nextUrl.searchParams.get("next"))
  const url = new URL("/sign-in", request.url)
  url.searchParams.set("next", next)
  url.searchParams.set("ended", "1")
  const response = NextResponse.redirect(url)
  response.cookies.delete(SESSION_COOKIE)
  return response
}
