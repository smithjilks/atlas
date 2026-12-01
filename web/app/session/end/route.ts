import { NextResponse, type NextRequest } from "next/server"

import { deleteTokens, REFRESH_COOKIE } from "@/lib/auth/cookies"
import { revokeRefreshToken } from "@/lib/auth/refresh"
import { safeReturnPath } from "@/lib/forms"

/**
 * Ends a session the API no longer accepts (for example a member removed from the workspace)
 * and sends the user to sign in. Pages can't delete cookies while rendering, so they redirect
 * here; without it the proxy would see the stale cookies and bounce the user off the sign-in page.
 */
export async function GET(request: NextRequest) {
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value
  if (refreshToken) {
    await revokeRefreshToken(refreshToken)
  }
  const next = safeReturnPath(request.nextUrl.searchParams.get("next"))
  const url = new URL("/sign-in", request.url)
  url.searchParams.set("next", next)
  url.searchParams.set("ended", "1")
  const response = NextResponse.redirect(url)
  deleteTokens(response.cookies)
  return response
}
