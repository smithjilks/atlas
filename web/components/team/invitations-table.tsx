"use client"

import { RotateCw, X } from "lucide-react"
import { useTransition } from "react"
import { toast } from "sonner"

import {
  cancelInvitation,
  resendInvitation,
} from "@/app/(app)/invitations/actions"
import { roleLabel } from "@/components/app/roles"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { Invitation } from "@/lib/api/types"
import { formatDate, timeUntil } from "@/lib/format"

import { ConfirmButton } from "./confirm-button"

/** Pending invitations, with resend (new link, new 7 days) and cancel. */
export function InvitationsTable({
  invitations,
}: {
  invitations: Invitation[]
}) {
  const [pending, startTransition] = useTransition()

  function resend(invitation: Invitation) {
    startTransition(async () => {
      const result = await resendInvitation(invitation.id)
      if (result.ok) {
        toast.success(
          `Sent a new link to ${invitation.email}. The old one no longer works.`
        )
      } else {
        toast.error(result.error)
      }
    })
  }

  function cancel(invitation: Invitation) {
    startTransition(async () => {
      const result = await cancelInvitation(invitation.id)
      if (result.ok) {
        toast.success(`Cancelled the invitation for ${invitation.email}.`)
      } else {
        toast.error(result.error)
      }
    })
  }

  if (invitations.length === 0) {
    return (
      <p className="px-4 py-10 text-center text-muted-foreground">
        No pending invitations.
      </p>
    )
  }

  return (
    <Table aria-busy={pending}>
      <TableHeader className="bg-secondary">
        <TableRow className="hover:bg-transparent">
          <TableHead className="h-12 px-4 font-bold text-secondary-foreground">
            Email
          </TableHead>
          <TableHead className="font-bold text-secondary-foreground">
            Role
          </TableHead>
          <TableHead className="hidden font-bold text-secondary-foreground md:table-cell">
            Sent
          </TableHead>
          <TableHead className="font-bold text-secondary-foreground">
            Expires
          </TableHead>
          <TableHead className="pr-4 text-right font-bold text-secondary-foreground">
            <span className="sr-only">Actions</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {invitations.map((invitation) => {
          const expires = timeUntil(invitation.expiresAt)
          const expired = expires === "expired"
          return (
            <TableRow key={invitation.id}>
              <TableCell className="px-4 py-3 font-bold text-heading">
                {invitation.email}
              </TableCell>
              <TableCell>
                <Badge variant="secondary">{roleLabel(invitation.role)}</Badge>
              </TableCell>
              <TableCell className="hidden text-muted-foreground md:table-cell">
                {formatDate(invitation.createdAt)}
              </TableCell>
              <TableCell>
                <span className="flex items-center gap-2">
                  <span
                    aria-hidden
                    className={`size-2 rounded-full ${expired ? "bg-destructive" : "bg-warning"}`}
                  />
                  <span
                    className={
                      expired ? "text-destructive" : "text-muted-foreground"
                    }
                  >
                    {expired ? "Expired" : expires}
                  </span>
                </span>
              </TableCell>
              <TableCell className="pr-4 text-right whitespace-nowrap">
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={pending}
                  onClick={() => resend(invitation)}
                  aria-label={`Resend invitation to ${invitation.email}`}
                >
                  <RotateCw aria-hidden />
                  <span className="hidden sm:inline">Resend</span>
                </Button>
                <ConfirmButton
                  trigger={
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      disabled={pending}
                      aria-label={`Cancel invitation to ${invitation.email}`}
                    >
                      <X className="text-destructive" />
                    </Button>
                  }
                  title={`Cancel the invitation to ${invitation.email}?`}
                  description="The link in their email stops working. You can invite them again later."
                  confirmLabel="Cancel invitation"
                  onConfirm={() => cancel(invitation)}
                />
              </TableCell>
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}
