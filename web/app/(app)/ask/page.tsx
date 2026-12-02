import type { Metadata } from "next"
import { redirect } from "next/navigation"
import { z } from "zod"

import { PageHeader } from "@/components/app/page-header"
import { Chat } from "@/components/ai/chat"
import { ConversationHistoryButton } from "@/components/ai/conversation-history"
import { ConversationList } from "@/components/ai/conversation-list"
import { turnsFrom } from "@/lib/ai/turns"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type {
  AiSettings,
  Conversation,
  ConversationSummary,
} from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Ask · Atlas" }

export default async function AskPage({
  searchParams,
}: {
  searchParams: Promise<{ c?: string | string[] }>
}) {
  const session = await requireTenantSession("/ask")
  const { c } = await searchParams
  const requested = z.uuid().safeParse(c)
  const [settings, conversations, conversation] = await Promise.all([
    api<AiSettings | undefined>("/api/ai-settings"),
    api<ConversationSummary[]>("/api/conversations"),
    requested.success ? find(requested.data) : Promise.resolve(null),
  ])
  if (c && !conversation) {
    // Deleted, someone else's, or not an id: start fresh.
    redirect("/ask")
  }
  const currentId = conversation?.id ?? null
  return (
    <>
      <PageHeader title={conversation?.title ?? "Ask"}>
        <ConversationHistoryButton
          conversations={conversations}
          currentId={currentId}
        />
      </PageHeader>
      <div className="flex flex-1 gap-6 p-4 md:p-6">
        <aside className="sticky top-24 hidden max-h-[calc(100svh-8rem)] w-64 shrink-0 overflow-y-auto lg:block">
          <ConversationList
            conversations={conversations}
            currentId={currentId}
          />
        </aside>
        <Chat
          // A different conversation is a fresh chat.
          key={currentId ?? "new"}
          workspaceName={session.tenant.name}
          canManageSettings={can(session, "SETTINGS_MANAGE")}
          configured={Boolean(settings)}
          conversationId={currentId}
          initialTurns={conversation ? turnsFrom(conversation.messages) : []}
        />
      </div>
    </>
  )
}

async function find(id: string): Promise<Conversation | null> {
  try {
    return await api<Conversation>(`/api/conversations/${id}`)
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null
    }
    throw error
  }
}
