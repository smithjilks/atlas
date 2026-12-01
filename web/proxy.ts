import { NextResponse, type NextRequest } from "next/server"

import { SESSION_COOKIE } from "@/lib/auth/session-cookie-name"

/** Pages anyone can open. Everything else needs a session cookie. */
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
 * Optimistic redirects from the cookie alone (no API call): signed-out visitors go to sign-in,
 * signed-in ones skip it. Pages still check the session with the API before showing data.
 */
export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl
  const signedIn = request.cookies.has(SESSION_COOKIE)
  const isPublic = PUBLIC_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`)
  )

  if (!signedIn && !isPublic) {
    const url = new URL("/sign-in", request.url)
    url.searchParams.set("next", pathname + search)
    return NextResponse.redirect(url)
  }
  if (signedIn && SIGNED_OUT_ONLY.includes(pathname)) {
    return NextResponse.redirect(new URL("/", request.url))
  }
  return NextResponse.next()
}

export const config = {
  matcher: [
    "/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:png|svg|jpg|ico)$).*)",
  ],
}
