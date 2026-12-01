"use client"

import { useActionState } from "react"

import { createTenant } from "@/app/(app)/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { FieldGroup } from "@/components/ui/field"

export function CreateTenantForm() {
  const [state, action] = useActionState(createTenant, {})
  return (
    <form action={action} noValidate>
      <FieldGroup>
        <FormAlert message={state.formError} />
        <FormField
          name="name"
          label="Workspace name"
          placeholder="e.g. Acme Logistics"
          description="Usually your company or team. You can belong to several workspaces."
          required
          autoFocus
          maxLength={100}
          defaultValue={state.values?.name}
          errors={state.fieldErrors?.name}
        />
        <SubmitButton className="w-full">Create workspace</SubmitButton>
      </FieldGroup>
    </form>
  )
}
