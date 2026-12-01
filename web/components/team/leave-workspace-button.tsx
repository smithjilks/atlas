"use client"

import { LogOut } from "lucide-react"
import { useTransition } from "react"
import { toast } from "sonner"

import { leaveWorkspace } from "@/app/(app)/members/actions"
import { Button } from "@/components/ui/button"

import { ConfirmButton } from "./confirm-button"

export function LeaveWorkspaceButton({
  workspaceName,
}: {
  workspaceName: string
}) {
  const [pending, startTransition] = useTransition()
  return (
    <ConfirmButton
      trigger={
        <Button
          variant="outline"
          disabled={pending}
          aria-label="Leave workspace"
        >
          <LogOut aria-hidden />
          <span className="hidden sm:inline">Leave workspace</span>
        </Button>
      }
      title={`Leave ${workspaceName}?`}
      description="You lose access to this workspace and its documents. An admin can invite you back. You'll be signed out and can sign in to your other workspaces."
      confirmLabel="Leave"
      onConfirm={() =>
        startTransition(async () => {
          const result = await leaveWorkspace(workspaceName)
          if (result && !result.ok) {
            toast.error(result.error)
          }
        })
      }
    />
  )
}
