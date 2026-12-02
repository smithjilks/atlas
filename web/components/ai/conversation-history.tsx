"use client"

import { History } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"
import type { ConversationSummary } from "@/lib/api/types"

import { ConversationList } from "./conversation-list"

/** On small screens the conversation list opens in a sheet from the page header. */
export function ConversationHistoryButton({
  conversations,
  currentId,
}: {
  conversations: ConversationSummary[]
  currentId: string | null
}) {
  const [open, setOpen] = useState(false)
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button variant="outline" className="lg:hidden">
          <History aria-hidden />
          History
        </Button>
      </SheetTrigger>
      <SheetContent side="right" className="w-80 p-4">
        <SheetHeader className="p-0">
          <SheetTitle>Conversations</SheetTitle>
          <SheetDescription>
            Only you can see your conversations.
          </SheetDescription>
        </SheetHeader>
        <ConversationList
          conversations={conversations}
          currentId={currentId}
          onNavigate={() => setOpen(false)}
        />
      </SheetContent>
    </Sheet>
  )
}
