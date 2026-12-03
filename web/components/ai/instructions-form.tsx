"use client"

import { useActionState, useEffect } from "react"
import { useFormStatus } from "react-dom"
import { toast } from "sonner"

import {
  saveInstructions,
  type InstructionsState,
} from "@/app/(app)/settings/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { Button } from "@/components/ui/button"
import {
  Field,
  FieldDescription,
  FieldError,
  FieldLabel,
} from "@/components/ui/field"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import type { InstructionVersion } from "@/lib/api/types"

/**
 * Writes a new version of the workspace's answer instructions, starting from the one in use (or
 * the latest). Saving never changes an earlier version.
 */
export function InstructionsForm({
  start,
}: {
  start: InstructionVersion | null
}) {
  const [state, action] = useActionState<InstructionsState, FormData>(
    saveInstructions,
    {}
  )
  useEffect(() => {
    if (state.saved) {
      toast.success(
        state.saved.active
          ? `Saved version ${state.saved.version}. Answers use it now.`
          : `Saved version ${state.saved.version}. Answers don't use it until you activate it.`
      )
    }
  }, [state.saved])
  const values = state.values
  return (
    <form action={action} noValidate className="flex flex-col gap-4">
      <FormAlert message={state.formError} />
      <TextField
        name="systemPrompt"
        label="System prompt"
        description="Who Atlas answers as, what to focus on, the tone to use. Atlas's own rules still come first: answers keep citing your documents, and the guardrails stay on."
        placeholder="You answer for the Acme IT helpdesk. Keep a friendly, plain tone and point people to the service desk when a document says to."
        defaultValue={values?.systemPrompt ?? start?.systemPrompt ?? ""}
        errors={state.fieldErrors?.systemPrompt}
        rows={5}
      />
      <TextField
        name="answerFormat"
        label="Answer format (optional)"
        description="How answers are laid out."
        placeholder="Start with a one-sentence answer, then the details as bullet points."
        defaultValue={values?.answerFormat ?? start?.answerFormat ?? ""}
        errors={state.fieldErrors?.answerFormat}
        rows={3}
      />
      <Field data-invalid={Boolean(state.fieldErrors?.note) || undefined}>
        <FieldLabel htmlFor="field-note">What changed (optional)</FieldLabel>
        <Input
          id="field-note"
          name="note"
          maxLength={200}
          defaultValue={values?.note ?? ""}
          placeholder="Shorter answers for the helpdesk"
        />
        {state.fieldErrors?.note && (
          <FieldError
            errors={state.fieldErrors.note.map((message) => ({ message }))}
          />
        )}
      </Field>
      <SaveButtons />
    </form>
  )
}

function TextField({
  name,
  label,
  description,
  errors,
  ...textarea
}: {
  name: string
  label: string
  description: string
  errors?: string[]
} & Omit<React.ComponentProps<typeof Textarea>, "name">) {
  const id = `field-${name}`
  const invalid = Boolean(errors?.length)
  return (
    <Field data-invalid={invalid || undefined}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Textarea
        id={id}
        name={name}
        aria-invalid={invalid || undefined}
        aria-describedby={invalid ? `${id}-error` : `${id}-description`}
        {...textarea}
      />
      {invalid ? (
        <FieldError
          id={`${id}-error`}
          errors={errors!.map((message) => ({ message }))}
        />
      ) : (
        <FieldDescription id={`${id}-description`}>
          {description}
        </FieldDescription>
      )}
    </Field>
  )
}

function SaveButtons() {
  const { pending } = useFormStatus()
  return (
    <div className="flex flex-wrap gap-2">
      <Button type="submit" name="intent" value="use" disabled={pending}>
        Save and use
      </Button>
      <Button
        type="submit"
        name="intent"
        value="draft"
        variant="outline"
        disabled={pending}
      >
        Save as draft
      </Button>
    </div>
  )
}
