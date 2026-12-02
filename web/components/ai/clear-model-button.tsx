"use client"

import { Trash2 } from "lucide-react"
import { useTransition } from "react"
import { toast } from "sonner"

import { clearModelSettings } from "@/app/(app)/settings/actions"
import { ConfirmButton } from "@/components/team/confirm-button"
import { Button } from "@/components/ui/button"

export function ClearModelButton() {
  const [pending, startTransition] = useTransition()
  return (
    <ConfirmButton
      trigger={
        <Button variant="outline" disabled={pending}>
          <Trash2 aria-hidden />
          Remove model
        </Button>
      }
      title="Remove this workspace's model?"
      description="The model and its API key are deleted. Nobody in the workspace can ask questions until an admin sets one up again."
      confirmLabel="Remove"
      onConfirm={() =>
        startTransition(async () => {
          const result = await clearModelSettings()
          if (result.ok) {
            toast.success("Model removed.")
          } else {
            toast.error(result.error)
          }
        })
      }
    />
  )
}
