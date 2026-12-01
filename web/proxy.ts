import { NextResponse, type NextRequest } from "next/server"

import {
  deleteTokens,
  REFRESH_COOKIE,
  SESSION_COOKIE,
  writeTokens,
  type Tokens,
} from "@/lib/auth/cookies"
import { needsRefresh, refreshTokens } from "@/lib/auth/refresh"

/** Pages anyone can open. Everything else needs a session. */
const PUBLIC_PATHS = [
  "/sign-in",
  "/sign-up",
  "/invite",
  "/session/end",
  "/design-system",
]
/** Pages that make no sense once signed in. */
const SIGNED_OUT_ONLY = ["/sign-in", "/sign-up"]

/**
 * Keeps the session fresh and makes optimistic redirects from the cookies (pages still check the
 * session with the API before showing data):
 * - an access token that is missing or about to expire is refreshed first; the new cookies go on
 *   the response, and Next.js passes them to the page rendering this same request;
 * - signed-out visitors go to sign-in and come back afterwards; signed-in ones skip it.
 */
export async function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl
  const update = await refreshIfNeeded(request)
  const signedIn =
    update?.kind === "refreshed" ||
    (update?.kind !== "rejected" && request.cookies.has(SESSION_COOKIE))
  const isPublic = PUBLIC_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`)
  )

  let response: NextResponse
  if (!signedIn && !isPublic) {
    const url = new URL("/sign-in", request.url)
    url.searchParams.set("next", pathname + search)
    if (update?.kind === "rejected") {
      url.searchParams.set("ended", "1")
    }
    response = NextResponse.redirect(url)
  } else if (signedIn && SIGNED_OUT_ONLY.includes(pathname)) {
    response = NextResponse.redirect(new URL("/", request.url))
  } else {
    response = NextResponse.next()
  }

  if (update?.kind === "refreshed") {
    writeTokens(response.cookies, update.tokens)
  } else if (update?.kind === "rejected") {
    deleteTokens(response.cookies)
  }
  return response
}

async function refreshIfNeeded(
  request: NextRequest
): Promise<
  { kind: "refreshed"; tokens: Tokens } | { kind: "rejected" } | undefined
> {
  const refreshToken = request.cookies.get(REFRESH_COOKIE)?.value
  if (
    !refreshToken ||
    !needsRefresh(request.cookies.get(SESSION_COOKIE)?.value)
  ) {
    return undefined
  }
  const outcome = await refreshTokens(refreshToken)
  return outcome.kind === "unavailable" ? undefined : outcome
}

export const config = {
  matcher: [
    "/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:png|svg|jpg|ico)$).*)",
  ],
}
