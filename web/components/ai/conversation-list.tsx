"use client"

import { MessageSquarePlus, Trash2 } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useTransition } from "react"
import { toast } from "sonner"

import { deleteConversation } from "@/app/(app)/ask/actions"
import { ConfirmButton } from "@/components/team/confirm-button"
import { Button } from "@/components/ui/button"
import type { ConversationSummary } from "@/lib/api/types"
import { formatRelative } from "@/lib/format"
import { cn } from "@/lib/utils"

/** The member's recent conversations, newest first, with a way to start a new one. */
export function ConversationList({
  conversations,
  currentId,
  onNavigate,
}: {
  conversations: ConversationSummary[]
  currentId: string | null
  /** Called after picking one, e.g. to close the sheet it's shown in. */
  onNavigate?: () => void
}) {
  return (
    <nav aria-label="Conversations" className="flex flex-col gap-3">
      <Button asChild variant="outline" className="justify-start">
        <Link href="/ask" onClick={onNavigate}>
          <MessageSquarePlus aria-hidden />
          New conversation
        </Link>
      </Button>
      {conversations.length === 0 ? (
        <p className="px-1 text-sm text-muted-foreground">
          Your conversations show up here.
        </p>
      ) : (
        <ul className="flex flex-col gap-1">
          {conversations.map((conversation) => (
            <ConversationItem
              key={conversation.id}
              conversation={conversation}
              current={conversation.id === currentId}
              onNavigate={onNavigate}
            />
          ))}
        </ul>
      )}
    </nav>
  )
}

function ConversationItem({
  conversation,
  current,
  onNavigate,
}: {
  conversation: ConversationSummary
  current: boolean
  onNavigate?: () => void
}) {
  const router = useRouter()
  const [pending, startTransition] = useTransition()
  return (
    <li
      className={cn(
        "group flex items-center gap-1 rounded-md pr-1 hover:bg-accent",
        current && "bg-accent"
      )}
    >
      <Link
        href={`/ask?c=${conversation.id}`}
        onClick={onNavigate}
        aria-current={current ? "page" : undefined}
        className="flex min-w-0 flex-1 flex-col px-3 py-2"
      >
        <span
          className={cn(
            "truncate text-sm",
            current && "font-bold text-heading"
          )}
        >
          {conversation.title}
        </span>
        {/* Rendered on the server and again in the browser a moment later. */}
        <span
          className="text-xs text-muted-foreground"
          suppressHydrationWarning
        >
          {formatRelative(conversation.updatedAt)}
        </span>
      </Link>
      <ConfirmButton
        trigger={
          <Button
            variant="ghost"
            size="icon"
            className="size-8 shrink-0 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            disabled={pending}
            aria-label={`Delete conversation: ${conversation.title}`}
          >
            <Trash2 aria-hidden />
          </Button>
        }
        title="Delete this conversation?"
        description={`"${conversation.title}" and its answers are deleted. This can't be undone.`}
        confirmLabel="Delete"
        onConfirm={() =>
          startTransition(async () => {
            const result = await deleteConversation(conversation.id)
            if (!result.ok) {
              toast.error(result.error)
            } else if (current) {
              router.push("/ask")
            }
          })
        }
      />
    </li>
  )
}
