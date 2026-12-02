import type { Metadata } from "next"

import { PageHeader } from "@/components/app/page-header"
import { Chat } from "@/components/ai/chat"
import { api } from "@/lib/api/client"
import type { AiSettings } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Ask · Atlas" }

export default async function AskPage() {
  const session = await requireTenantSession("/ask")
  const settings = await api<AiSettings | undefined>("/api/ai-settings")
  return (
    <>
      <PageHeader title="Ask" />
      <div className="flex flex-1 flex-col p-4 md:p-6">
        <Chat
          workspaceName={session.tenant.name}
          canManageSettings={can(session, "SETTINGS_MANAGE")}
          configured={Boolean(settings)}
        />
      </div>
    </>
  )
}
