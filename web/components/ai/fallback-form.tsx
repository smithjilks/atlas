"use client"

import { Trash2 } from "lucide-react"
import { useActionState, useEffect, useState, useTransition } from "react"
import { toast } from "sonner"

import {
  clearFallback,
  saveFallback,
  type FallbackState,
} from "@/app/(app)/settings/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { ConfirmButton } from "@/components/team/confirm-button"
import { Button } from "@/components/ui/button"
import { Field, FieldLabel } from "@/components/ui/field"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { PROVIDERS, providerInfo } from "@/lib/ai/providers"
import type { AiProvider, AiSettings } from "@/lib/api/types"

import { ProviderLogo } from "./provider-logo"

/** An optional second provider, used only when the main one is down or rate limited. */
export function FallbackForm({ current }: { current: AiSettings }) {
  const [state, action] = useActionState<FallbackState, FormData>(
    saveFallback,
    {}
  )
  const [pending, startTransition] = useTransition()
  const saved = state.saved ?? current
  const [provider, setProvider] = useState<AiProvider>(
    (state.values?.fallbackProvider as AiProvider | undefined) ??
      saved.fallbackProvider ??
      (current.provider === "OPENAI" ? "ANTHROPIC" : "OPENAI")
  )
  const info = providerInfo(provider)
  const keyOnFile = saved.hasFallbackKey && saved.fallbackProvider === provider

  useEffect(() => {
    if (state.saved) {
      toast.success(
        `Saved. If ${state.saved.model} is unavailable, ${state.saved.fallbackModel} answers instead.`
      )
    }
  }, [state.saved])

  return (
    <form action={action} noValidate className="flex flex-col gap-4">
      <FormAlert message={state.formError} />
      <div className="grid gap-4 md:grid-cols-2">
        <Field>
          <FieldLabel htmlFor="fallback-provider">Fallback provider</FieldLabel>
          <input type="hidden" name="fallbackProvider" value={provider} />
          <Select
            value={provider}
            onValueChange={(value) => setProvider(value as AiProvider)}
          >
            <SelectTrigger id="fallback-provider" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {PROVIDERS.map((option) => (
                <SelectItem key={option.id} value={option.id}>
                  <ProviderLogo provider={option.id} className="size-4" />
                  {option.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        <FormField
          key={`fallback-model-${provider}`}
          name="fallbackModel"
          label="Fallback model"
          list={`fallback-models-${provider}`}
          autoComplete="off"
          spellCheck={false}
          required
          placeholder={info.models[0]}
          defaultValue={
            state.values?.fallbackProvider === provider
              ? state.values.fallbackModel
              : saved.fallbackProvider === provider
                ? (saved.fallbackModel ?? "")
                : info.models[0]
          }
          errors={state.fieldErrors?.fallbackModel}
        />
        <datalist id={`fallback-models-${provider}`}>
          {info.models.map((model) => (
            <option key={model} value={model} />
          ))}
        </datalist>
        {info.needsApiKey && (
          <FormField
            key={`fallback-key-${provider}`}
            name="fallbackKey"
            label="Fallback API key"
            type="password"
            autoComplete="off"
            spellCheck={false}
            required={!keyOnFile}
            placeholder={
              keyOnFile
                ? `Saved key ending in ${saved.fallbackKeyHint ?? "····"}`
                : info.keyPlaceholder
            }
            description={
              keyOnFile
                ? "Leave empty to keep the saved key."
                : "Stored encrypted, like the main key."
            }
            errors={state.fieldErrors?.fallbackKey}
          />
        )}
        {info.takesBaseUrl && (
          <FormField
            key={`fallback-url-${provider}`}
            name="fallbackBaseUrl"
            label="Fallback Ollama server address"
            type="url"
            autoComplete="off"
            spellCheck={false}
            required
            placeholder="http://localhost:11434"
            defaultValue={
              state.values?.fallbackBaseUrl ??
              (saved.fallbackProvider === "OLLAMA"
                ? (saved.fallbackBaseUrl ?? "")
                : "")
            }
            errors={state.fieldErrors?.fallbackBaseUrl}
          />
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        <SubmitButton>
          {saved.fallbackProvider ? "Save fallback" : "Add fallback"}
        </SubmitButton>
        {saved.fallbackProvider && (
          <ConfirmButton
            trigger={
              <Button type="button" variant="outline" disabled={pending}>
                <Trash2 aria-hidden />
                Remove fallback
              </Button>
            }
            title="Remove the fallback provider?"
            description="When the main model is unavailable, members see an error instead of an answer from the fallback."
            confirmLabel="Remove"
            onConfirm={() =>
              startTransition(async () => {
                const result = await clearFallback()
                if (result.ok) {
                  toast.success("Fallback removed.")
                } else {
                  toast.error(result.error)
                }
              })
            }
          />
        )}
      </div>
    </form>
  )
}
