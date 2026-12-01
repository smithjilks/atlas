"use client"

import { useActionState } from "react"

import { signUp } from "@/app/(auth)/actions"
import { FieldGroup } from "@/components/ui/field"

import { FormAlert } from "./form-alert"
import { FormField } from "./form-field"
import { SubmitButton } from "./submit-button"

export function SignUpForm({ next }: { next?: string }) {
  const [state, action] = useActionState(signUp, {})
  return (
    <form action={action} noValidate>
      <input type="hidden" name="next" value={next ?? "/"} />
      <FieldGroup>
        <FormAlert message={state.formError} />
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
          name="email"
          label="Work email"
          type="email"
          autoComplete="email"
          required
          defaultValue={state.values?.email}
          errors={state.fieldErrors?.email}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          autoComplete="new-password"
          required
          description="At least 8 characters. A short phrase is easier to remember."
          errors={state.fieldErrors?.password}
        />
        <SubmitButton className="w-full">Create account</SubmitButton>
      </FieldGroup>
    </form>
  )
}
