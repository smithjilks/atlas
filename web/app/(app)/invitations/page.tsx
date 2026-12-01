import type { Metadata } from "next"

import { PageHeader } from "@/components/app/page-header"
import { InvitationsTable } from "@/components/team/invitations-table"
import { InviteForm } from "@/components/team/invite-form"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { api } from "@/lib/api/client"
import type { Invitation } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Invitations · Atlas" }

export default async function InvitationsPage() {
  const session = await requireTenantSession("/invitations")
  if (!can(session, "MEMBERS_MANAGE")) {
    return (
      <>
        <PageHeader title="Invitations" />
        <div className="p-4 md:p-6">
          <Card>
            <CardHeader>
              <CardTitle className="text-heading">
                Only admins can invite people
              </CardTitle>
              <CardDescription>
                Ask an admin of {session.tenant.name} to invite your teammate.
              </CardDescription>
            </CardHeader>
          </Card>
        </div>
      </>
    )
  }
  const invitations = await api<Invitation[]>("/api/invitations")
  return (
    <>
      <PageHeader title="Invitations" />
      <div className="flex flex-col gap-6 p-4 md:p-6">
        <Card>
          <CardHeader>
            <CardTitle className="text-lg text-heading">
              Invite a teammate
            </CardTitle>
            <CardDescription>
              They&apos;ll get an email with a link to join{" "}
              {session.tenant.name}. The link works for 7 days.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <InviteForm />
          </CardContent>
        </Card>
        <section
          aria-labelledby="pending-heading"
          className="flex flex-col gap-3"
        >
          <h2 id="pending-heading" className="text-lg font-bold text-heading">
            Pending invitations
          </h2>
          <Card className="overflow-hidden p-0">
            <InvitationsTable invitations={invitations} />
          </Card>
        </section>
      </div>
    </>
  )
}
