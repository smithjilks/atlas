import { Badge } from "@/components/ui/badge"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { GuardEvent } from "@/lib/api/types"
import { formatRelative } from "@/lib/format"

const WHAT: Record<GuardEvent["stage"], string> = {
  question: "Question",
  excerpt: "Document excerpt",
  web: "Web result",
  answer: "Answer",
}

/** What the guardrails stopped in this workspace, newest first. */
export function GuardEventsTable({ events }: { events: GuardEvent[] }) {
  if (events.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Nothing has been blocked or withheld.
      </p>
    )
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>When</TableHead>
          <TableHead>What</TableHead>
          <TableHead>Why</TableHead>
          <TableHead className="w-1/2">Text</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {events.map((event) => (
          <TableRow key={event.id}>
            <TableCell className="whitespace-nowrap text-muted-foreground">
              {formatRelative(event.createdAt)}
            </TableCell>
            <TableCell>
              <div className="flex flex-col gap-1">
                <span>{WHAT[event.stage]}</span>
                <Badge
                  variant={
                    event.action === "blocked" ? "destructive" : "secondary"
                  }
                >
                  {event.action}
                </Badge>
              </div>
            </TableCell>
            <TableCell className="whitespace-normal">
              {event.reason}
              <span className="block text-xs text-muted-foreground">
                by {event.layer}
              </span>
            </TableCell>
            <TableCell className="break-words whitespace-normal text-muted-foreground">
              {event.sample}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
