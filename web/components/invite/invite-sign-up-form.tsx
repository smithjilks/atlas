"use client"

import { useActionState } from "react"

import { signUpWithInvitation } from "@/app/invite/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { FieldGroup } from "@/components/ui/field"

/** Sign-up for an invitee: the email is fixed to the invited address. */
export function InviteSignUpForm({
  token,
  email,
  workspace,
}: {
  token: string
  email: string
  workspace: string
}) {
  const [state, action] = useActionState(signUpWithInvitation, {})
  return (
    <form action={action} noValidate>
      <input type="hidden" name="token" value={token} />
      <FieldGroup>
        <FormAlert message={state.formError} />
        <FormField
          name="email"
          label="Email"
          type="email"
          value={email}
          readOnly
          description="Invitations are for one address."
        />
        <FormField
          name="displayName"
          label="Name"
          autoComplete="name"
          required
          autoFocus
          defaultValue={state.values?.displayName}
          errors={state.fieldErrors?.displayName}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          required
          description="At least 8 characters."
          errors={state.fieldErrors?.password}
        />
        <SubmitButton className="w-full">
          Create account and join {workspace}
        </SubmitButton>
      </FieldGroup>
    </form>
  )
}
