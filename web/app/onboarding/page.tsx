import type { Metadata } from "next"
import Link from "next/link"

import { CreateTenantForm } from "@/components/app/create-tenant-form"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Wordmark } from "@/components/wordmark"
import { requireSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Create a workspace · Atlas" }

/** Create a workspace: the first step for new accounts, and reachable from the workspace menu. */
export default async function OnboardingPage() {
  const session = await requireSession("/onboarding")
  const firstWorkspace = session.tenants.length === 0
  return (
    <div className="flex min-h-svh flex-col bg-muted px-4 py-8">
      <Link href="/" className="self-start" aria-label="Atlas home">
        <Wordmark />
      </Link>
      <main className="flex flex-1 items-center justify-center py-8">
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle
              role="heading"
              aria-level={1}
              className="text-2xl text-heading"
            >
              {firstWorkspace ? "Create your workspace" : "Create a workspace"}
            </CardTitle>
            <CardDescription>
              {firstWorkspace
                ? `Welcome, ${session.user.displayName}. A workspace holds your team's documents and members; you'll be its admin.`
                : "You'll be the admin of the new workspace."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <CreateTenantForm />
          </CardContent>
          <CardFooter className="justify-center text-sm text-muted-foreground">
            {firstWorkspace ? (
              <span>
                Been invited? Open the link in your invitation email to join
                that workspace.
              </span>
            ) : (
              <Link
                href="/"
                className="font-bold text-info underline-offset-4 hover:underline"
              >
                Back to {session.tenant?.name ?? "Atlas"}
              </Link>
            )}
          </CardFooter>
        </Card>
      </main>
    </div>
  )
}
