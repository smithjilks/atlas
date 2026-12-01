import Link from "next/link"

import { Wordmark } from "@/components/wordmark"

/** Signed-out pages: the wordmark and one centred card on the muted surface. */
export default function AuthLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <div className="flex min-h-svh flex-col bg-muted px-4 py-8">
      <Link href="/" className="self-start" aria-label="Atlas home">
        <Wordmark />
      </Link>
      <main className="flex flex-1 items-center justify-center py-8">
        <div className="w-full max-w-md">{children}</div>
      </main>
    </div>
  )
}
