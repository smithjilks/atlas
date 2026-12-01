"use client"

import { useActionState } from "react"

import { acceptInvitation } from "@/app/invite/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { SubmitButton } from "@/components/auth/submit-button"

export function AcceptForm({
  token,
  workspace,
}: {
  token: string
  workspace: string
}) {
  const [state, action] = useActionState(acceptInvitation, {})
  return (
    <form action={action} className="flex flex-col gap-4">
      <input type="hidden" name="token" value={token} />
      <FormAlert message={state.formError} />
      <SubmitButton className="w-full">Join {workspace}</SubmitButton>
    </form>
  )
}
