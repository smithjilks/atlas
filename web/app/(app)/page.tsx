import { MessageSquareText, Users } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"

import { PageHeader } from "@/components/app/page-header"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Home · Atlas" }

export default async function HomePage() {
  const session = await requireTenantSession()
  const firstName = session.user.displayName.split(/\s+/)[0]
  return (
    <>
      <PageHeader title="Home" />
      <div className="flex flex-col gap-6 p-4 md:p-6">
        <div>
          <h2 className="text-2xl font-bold text-heading">
            Welcome, {firstName}
          </h2>
          <p className="text-muted-foreground">
            You&apos;re working in {session.tenant.name}.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <Card>
            <CardHeader>
              <MessageSquareText className="size-6 text-primary" aria-hidden />
              <CardTitle className="text-lg text-heading">
                Ask your documents
              </CardTitle>
              <CardDescription>
                Ask a question and get an answer from your team&apos;s
                documents, citing the passages it comes from.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex gap-2">
              <Button asChild>
                <Link href="/ask">Ask a question</Link>
              </Button>
              <Button asChild variant="outline">
                <Link href="/documents">
                  {can(session, "DOCUMENTS_WRITE")
                    ? "Upload documents"
                    : "View documents"}
                </Link>
              </Button>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <Users className="size-6 text-primary" aria-hidden />
              <CardTitle className="text-lg text-heading">Your team</CardTitle>
              <CardDescription>
                {can(session, "MEMBERS_MANAGE")
                  ? "Invite teammates and choose what each of them can do."
                  : "See who else is in this workspace."}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex gap-2">
              {can(session, "MEMBERS_MANAGE") && (
                <Button asChild>
                  <Link href="/invitations">Invite people</Link>
                </Button>
              )}
              <Button asChild variant="outline">
                <Link href="/members">View members</Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  )
}
