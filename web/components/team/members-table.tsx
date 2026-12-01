"use client"

import { Trash2 } from "lucide-react"
import { useTransition } from "react"
import { toast } from "sonner"

import { changeRole, removeMember } from "@/app/(app)/members/actions"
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
import type { Member, Role } from "@/lib/api/types"
import { formatDate } from "@/lib/format"

import { ConfirmButton } from "./confirm-button"
import { Person } from "./person"
import { RoleSelect } from "./role-select"

/** Everyone in the workspace. People who manage members can change roles and remove others. */
export function MembersTable({
  members,
  currentUserId,
  canManage,
}: {
  members: Member[]
  currentUserId: string
  canManage: boolean
}) {
  const [pending, startTransition] = useTransition()

  function onRoleChange(member: Member, role: Role) {
    startTransition(async () => {
      const result = await changeRole(member.userId, role)
      if (result.ok) {
        toast.success(
          `${member.displayName} is now ${article(role)} ${roleLabel(role)}.`
        )
      } else {
        toast.error(result.error)
      }
    })
  }

  function onRemove(member: Member) {
    startTransition(async () => {
      const result = await removeMember(member.userId)
      if (result.ok) {
        toast.success(`${member.displayName} was removed.`)
      } else {
        toast.error(result.error)
      }
    })
  }

  return (
    <Table aria-busy={pending}>
      <TableHeader className="bg-secondary">
        <TableRow className="hover:bg-transparent">
          <TableHead className="h-12 px-4 font-bold text-secondary-foreground">
            Name
          </TableHead>
          <TableHead className="font-bold text-secondary-foreground">
            Role
          </TableHead>
          <TableHead className="hidden font-bold text-secondary-foreground md:table-cell">
            Joined
          </TableHead>
          {canManage && (
            <TableHead className="w-16 pr-4 text-right font-bold text-secondary-foreground">
              <span className="sr-only">Actions</span>
            </TableHead>
          )}
        </TableRow>
      </TableHeader>
      <TableBody>
        {members.map((member) => {
          const isYou = member.userId === currentUserId
          return (
            <TableRow key={member.userId}>
              <TableCell className="max-w-48 px-4 py-3 md:max-w-none">
                <Person
                  name={member.displayName}
                  email={member.email}
                  you={isYou}
                />
              </TableCell>
              <TableCell>
                {canManage ? (
                  <RoleSelect
                    value={member.role}
                    onValueChange={(role) =>
                      role !== member.role && onRoleChange(member, role)
                    }
                    disabled={pending}
                    label={`Role for ${member.displayName}`}
                    className="h-9 w-32 bg-background"
                  />
                ) : (
                  <Badge
                    variant={member.role === "ADMIN" ? "default" : "secondary"}
                  >
                    {roleLabel(member.role)}
                  </Badge>
                )}
              </TableCell>
              <TableCell className="hidden text-muted-foreground md:table-cell">
                {formatDate(member.joinedAt)}
              </TableCell>
              {canManage && (
                <TableCell className="pr-4 text-right">
                  {!isYou && (
                    <ConfirmButton
                      trigger={
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          disabled={pending}
                          aria-label={`Remove ${member.displayName}`}
                        >
                          <Trash2 className="text-destructive" />
                        </Button>
                      }
                      title={`Remove ${member.displayName}?`}
                      description="They lose access to this workspace and its documents straight away. You can invite them again later."
                      confirmLabel="Remove"
                      onConfirm={() => onRemove(member)}
                    />
                  )}
                </TableCell>
              )}
            </TableRow>
          )
        })}
      </TableBody>
    </Table>
  )
}

function article(role: Role) {
  return role === "ADMIN" || role === "EDITOR" ? "an" : "a"
}
