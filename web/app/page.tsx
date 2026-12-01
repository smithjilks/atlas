import Link from "next/link"

import { Button } from "@/components/ui/button"

export default function Page() {
  return (
    <main className="flex min-h-svh flex-col items-start justify-center gap-6 px-4 sm:px-16">
      <p className="text-sm text-muted-foreground">Atlas</p>
      <h1 className="max-w-3xl text-display font-bold text-heading">
        Answers from your company&apos;s documents, with citations.
      </h1>
      <p className="max-w-xl text-title text-muted-foreground">
        The chat experience is on its way. In the meantime, the design system
        shows the building blocks.
      </p>
      <Button asChild>
        <Link href="/design-system">View the design system</Link>
      </Button>
    </main>
  )
}
