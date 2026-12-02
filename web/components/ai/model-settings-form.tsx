"use client"

import { ExternalLink } from "lucide-react"
import { useActionState, useEffect, useState } from "react"
import { toast } from "sonner"

import {
  saveModelSettings,
  type ModelSettingsState,
} from "@/app/(app)/settings/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import {
  Field,
  FieldDescription,
  FieldLabel,
  FieldLegend,
  FieldSet,
} from "@/components/ui/field"
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group"
import { PROVIDERS, providerInfo } from "@/lib/ai/providers"
import type { AiProvider, AiSettings } from "@/lib/api/types"
import { cn } from "@/lib/utils"

import { ProviderLogo } from "./provider-logo"

/** Pick the workspace's provider and model, and give it a key (or, for Ollama, an address). */
export function ModelSettingsForm({ current }: { current: AiSettings | null }) {
  const [state, action] = useActionState<ModelSettingsState, FormData>(
    saveModelSettings,
    {}
  )
  const [provider, setProvider] = useState<AiProvider>(
    (state.values?.provider as AiProvider | undefined) ??
      current?.provider ??
      "ANTHROPIC"
  )
  const info = providerInfo(provider)
  const saved = state.saved ?? current
  // A stored key only carries over while the provider stays the same.
  const keyOnFile = saved?.hasApiKey && saved.provider === provider

  useEffect(() => {
    if (state.saved) {
      toast.success(`Saved. Questions now go to ${state.saved.model}.`)
    }
  }, [state.saved])

  return (
    <form action={action} noValidate className="flex flex-col gap-6">
      <FormAlert message={state.formError} />
      <FieldSet>
        <FieldLegend>Provider</FieldLegend>
        <RadioGroup
          name="provider"
          value={provider}
          onValueChange={(value) => setProvider(value as AiProvider)}
          className="grid gap-3 sm:grid-cols-2"
        >
          {PROVIDERS.map((option) => (
            <FieldLabel
              key={option.id}
              htmlFor={`provider-${option.id}`}
              className={cn(
                "flex w-full cursor-pointer items-start gap-3 rounded-lg border p-4 font-normal",
                provider === option.id && "border-primary bg-accent"
              )}
            >
              <RadioGroupItem
                id={`provider-${option.id}`}
                value={option.id}
                className="mt-0.5"
              />
              <span className="flex flex-col gap-1">
                <span className="flex items-center gap-2 font-bold text-heading">
                  <ProviderLogo provider={option.id} />
                  {option.name}
                </span>
                <span className="text-sm text-muted-foreground">
                  {option.summary}
                </span>
              </span>
            </FieldLabel>
          ))}
        </RadioGroup>
      </FieldSet>

      <div className="grid gap-4 md:grid-cols-2">
        <FormField
          // Remount on provider change so the suggestion list and value follow it.
          key={`model-${provider}`}
          name="model"
          label="Model"
          placeholder={info.models[0]}
          list={`models-${provider}`}
          autoComplete="off"
          spellCheck={false}
          required
          defaultValue={
            state.values?.provider === provider
              ? state.values.model
              : saved?.provider === provider
                ? saved.model
                : info.models[0]
          }
          description={`Any ${info.name} model name, e.g. ${info.models.join(", ")}.`}
          errors={state.fieldErrors?.model}
        />
        <datalist id={`models-${provider}`}>
          {info.models.map((model) => (
            <option key={model} value={model} />
          ))}
        </datalist>

        {info.needsApiKey && (
          <FormField
            key={`key-${provider}`}
            name="apiKey"
            label="API key"
            type="password"
            autoComplete="off"
            spellCheck={false}
            placeholder={
              keyOnFile
                ? `Saved key ending in ${saved?.apiKeyHint ?? "····"}`
                : info.keyPlaceholder
            }
            required={!keyOnFile}
            description={
              keyOnFile
                ? "Leave empty to keep the saved key. It's stored encrypted and never shown again."
                : "Stored encrypted. Atlas never shows it again, only its last 4 characters."
            }
            errors={state.fieldErrors?.apiKey}
          />
        )}

        {info.takesBaseUrl && (
          <FormField
            key={`url-${provider}`}
            name="baseUrl"
            label="Ollama server address"
            type="url"
            autoComplete="off"
            spellCheck={false}
            placeholder="http://localhost:11434"
            required
            defaultValue={
              state.values?.baseUrl ??
              (saved?.provider === "OLLAMA" ? (saved.baseUrl ?? "") : "")
            }
            description="Your Atlas operator has to allow this address before questions can reach it."
            errors={state.fieldErrors?.baseUrl}
          />
        )}
      </div>

      {info.keysUrl && (
        <Field>
          <FieldDescription>
            <a
              href={info.keysUrl}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 underline underline-offset-4"
            >
              Create a {info.name} API key
              <ExternalLink className="size-3.5" aria-hidden />
            </a>{" "}
            Usage is billed to that account.
          </FieldDescription>
        </Field>
      )}

      <div>
        <SubmitButton>Save model</SubmitButton>
      </div>
    </form>
  )
}
