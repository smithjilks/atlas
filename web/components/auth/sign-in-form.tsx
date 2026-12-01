"use client"

import { useActionState } from "react"

import { signIn } from "@/app/(auth)/actions"
import { FieldGroup } from "@/components/ui/field"

import { FormAlert } from "./form-alert"
import { FormField } from "./form-field"
import { SubmitButton } from "./submit-button"

export function SignInForm({ next }: { next?: string }) {
  const [state, action] = useActionState(signIn, {})
  return (
    <form action={action} noValidate>
      <input type="hidden" name="next" value={next ?? "/"} />
      <FieldGroup>
        <FormAlert message={state.formError} />
        <FormField
          name="email"
          label="Email"
          type="email"
          autoComplete="email"
          required
          autoFocus
          defaultValue={state.values?.email}
          errors={state.fieldErrors?.email}
        />
        <FormField
          name="password"
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          errors={state.fieldErrors?.password}
        />
        <SubmitButton className="w-full">Sign in</SubmitButton>
      </FieldGroup>
    </form>
  )
}
