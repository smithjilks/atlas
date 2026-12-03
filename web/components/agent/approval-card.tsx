"use client"

import { Check, TicketPlus, X } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import type { AgentActivity } from "@/lib/api/types"

/**
 * What the assistant wants to do outside the conversation, shown before it happens. Nothing is
 * created until the member approves; declining tells the assistant, which carries on without it.
 */
export function ApprovalCard({
  call,
  deciding,
  onDecide,
}: {
  call: AgentActivity
  deciding: boolean
  onDecide: (approved: boolean) => void
}) {
  const args = call.arguments as {
    summary?: string
    description?: string
    priority?: string
  }
  return (
    <Card role="region" aria-label="Approval needed" className="border-primary">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-heading">
          <TicketPlus className="size-4" aria-hidden />
          Create this Jira ticket?
        </CardTitle>
        <CardDescription>
          The assistant is waiting for you. Nothing is created unless you
          approve.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <div className="flex items-start justify-between gap-3">
          <p className="font-bold text-heading">{args.summary}</p>
          {args.priority && <Badge variant="outline">{args.priority}</Badge>}
        </div>
        {args.description && (
          <p className="text-sm whitespace-pre-wrap text-muted-foreground">
            {args.description}
          </p>
        )}
      </CardContent>
      <CardFooter className="gap-2">
        <Button disabled={deciding} onClick={() => onDecide(true)}>
          <Check aria-hidden />
          Approve and create
        </Button>
        <Button
          variant="outline"
          disabled={deciding}
          onClick={() => onDecide(false)}
        >
          <X aria-hidden />
          Decline
        </Button>
      </CardFooter>
    </Card>
  )
}
