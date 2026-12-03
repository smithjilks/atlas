"use client"

import { useActionState, useEffect } from "react"
import { toast } from "sonner"

import {
  saveFastModel,
  type FastModelState,
} from "@/app/(app)/settings/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { providerInfo } from "@/lib/ai/providers"
import type { AiSettings } from "@/lib/api/types"

/** An optional cheaper model, on the same provider and key, for simple questions. */
export function FastModelForm({ current }: { current: AiSettings }) {
  const [state, action] = useActionState<FastModelState, FormData>(
    saveFastModel,
    {}
  )
  useEffect(() => {
    if (state.saved) {
      toast.success(
        state.saved.fastModel
          ? `Saved. Simple questions now go to ${state.saved.fastModel}.`
          : "Fast model turned off. Every question goes to the main model."
      )
    }
  }, [state.saved])
  const info = providerInfo(current.provider)
  const suggestions = info.models.filter((m) => m !== current.model)
  return (
    <form action={action} noValidate className="flex flex-col gap-4">
      <FormAlert message={state.formError} />
      <div className="grid gap-4 md:grid-cols-2">
        <FormField
          name="fastModel"
          label="Fast model"
          list="fast-models"
          autoComplete="off"
          spellCheck={false}
          placeholder={suggestions[0] ?? "Model name"}
          defaultValue={state.values?.fastModel ?? current.fastModel ?? ""}
          description={`A cheaper ${info.name} model, using the same key. Leave empty to send every question to ${current.model}.`}
          errors={state.fieldErrors?.fastModel}
        />
        <datalist id="fast-models">
          {suggestions.map((model) => (
            <option key={model} value={model} />
          ))}
        </datalist>
      </div>
      <div>
        <SubmitButton>Save fast model</SubmitButton>
      </div>
    </form>
  )
}
