import type { Metadata } from "next"

import { PageHeader } from "@/components/app/page-header"
import { LeaveWorkspaceButton } from "@/components/team/leave-workspace-button"
import { MembersTable } from "@/components/team/members-table"
import { Card } from "@/components/ui/card"
import { api } from "@/lib/api/client"
import type { Member } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Members · Atlas" }

export default async function MembersPage() {
  const session = await requireTenantSession("/members")
  const members = await api<Member[]>("/api/members")
  return (
    <>
      <PageHeader title="Members">
        <LeaveWorkspaceButton workspaceName={session.tenant.name} />
      </PageHeader>
      <div className="flex flex-col gap-4 p-4 md:p-6">
        <p className="text-muted-foreground">
          {members.length === 1 ? "1 person" : `${members.length} people`} in{" "}
          {session.tenant.name}.
        </p>
        <Card className="overflow-hidden p-0">
          <MembersTable
            members={members}
            currentUserId={session.user.id}
            canManage={can(session, "MEMBERS_MANAGE")}
          />
        </Card>
      </div>
    </>
  )
}
