"use client"

import { useActionState, useEffect } from "react"
import { toast } from "sonner"

import { invite, type InviteState } from "@/app/(app)/invitations/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { Field, FieldLabel } from "@/components/ui/field"
import type { Role } from "@/lib/api/types"

import { RoleSelect } from "./role-select"

/** Invite someone by email with a role. They get an email with a link that's valid for 7 days. */
export function InviteForm() {
  const [state, action] = useActionState<InviteState, FormData>(invite, {})

  useEffect(() => {
    if (state.sentTo) {
      toast.success(`Invitation sent to ${state.sentTo}.`)
    }
  }, [state])

  return (
    <form action={action} noValidate className="flex flex-col gap-4">
      <FormAlert message={state.formError} />
      <div className="grid gap-4 md:grid-cols-[1fr_14rem_auto] md:items-start">
        <FormField
          // Remount after a successful invite so the email field clears.
          key={state.sentTo ?? "email"}
          name="email"
          label="Email address"
          type="email"
          autoComplete="off"
          placeholder="teammate@company.com"
          required
          defaultValue={state.values?.email}
          errors={state.fieldErrors?.email}
        />
        <Field>
          <FieldLabel htmlFor="invite-role">Role</FieldLabel>
          <RoleSelect
            id="invite-role"
            name="role"
            defaultValue={(state.values?.role as Role | undefined) ?? "MEMBER"}
            className="h-12 w-full"
          />
        </Field>
        <SubmitButton className="h-12 md:mt-[1.625rem]">
          Send invitation
        </SubmitButton>
      </div>
    </form>
  )
}
