"use server"

import { revalidatePath } from "next/cache"
import { z } from "zod"

import { attempt, type ActionResult } from "@/lib/actions"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { AiSettings, InstructionsHistory } from "@/lib/api/types"
import { formValues, invalid, type FormState } from "@/lib/forms"

const FIELDS = ["provider", "model", "baseUrl", "apiKey"]

const settingsSchema = z.object({
  provider: z.enum(["ANTHROPIC", "OPENAI", "DEEPSEEK", "OLLAMA"], {
    error: "Choose a provider",
  }),
  model: z
    .string()
    .trim()
    .min(1, { error: "Enter a model name" })
    .max(100, { error: "Model names are at most 100 characters" }),
  baseUrl: z.string().trim(),
  apiKey: z.string().trim(),
})

export type ModelSettingsState = FormState & { saved?: AiSettings }

/**
 * Saves the workspace's model. An empty API key keeps the stored one when the provider is the
 * same; core never sends a key back, so the form can't show it.
 */
export async function saveModelSettings(
  _: ModelSettingsState,
  formData: FormData
): Promise<ModelSettingsState> {
  const values = formValues(formData, FIELDS)
  const parsed = settingsSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, values)
  }
  const { provider, model, baseUrl, apiKey } = parsed.data
  if (provider === "OLLAMA" && !baseUrl) {
    return {
      fieldErrors: { baseUrl: ["Enter your Ollama server's address"] },
      values,
    }
  }
  try {
    const saved = await api<AiSettings>("/api/ai-settings", {
      method: "PUT",
      body: {
        provider,
        model,
        baseUrl: provider === "OLLAMA" ? baseUrl : null,
        apiKey: apiKey || null,
      },
    })
    revalidatePath("/settings")
    revalidatePath("/ask")
    // Never echo the key back into the form.
    return { saved, values: { ...values, apiKey: "" } }
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return { formError: error.message, values: { ...values, apiKey: "" } }
    }
    throw error
  }
}

/** Removes the workspace's model and key; questions stop until an admin sets one again. */
export async function clearModelSettings(): Promise<ActionResult> {
  const result = await attempt(() =>
    api("/api/ai-settings", { method: "DELETE" })
  )
  revalidatePath("/settings")
  return result
}

const searchKeySchema = z.object({
  searchKey: z
    .string()
    .trim()
    .min(1, { error: "Enter your Tavily API key" })
    .max(200, { error: "Keys are at most 200 characters" }),
})

export type SearchKeyState = FormState & { saved?: AiSettings }

/** Gives the assistant web search with the workspace's own Tavily key. */
export async function saveSearchKey(
  _: SearchKeyState,
  formData: FormData
): Promise<SearchKeyState> {
  const parsed = searchKeySchema.safeParse(formValues(formData, ["searchKey"]))
  if (!parsed.success) {
    return invalid(parsed.error, {})
  }
  try {
    const saved = await api<AiSettings>("/api/ai-settings/search-key", {
      method: "PUT",
      body: { apiKey: parsed.data.searchKey },
    })
    revalidatePath("/settings")
    return { saved }
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return { formError: error.message }
    }
    throw error
  }
}

/** Removes the workspace's search key; web search falls back to the server's, if it has one. */
export async function clearSearchKey(): Promise<ActionResult> {
  const result = await attempt(() =>
    api("/api/ai-settings/search-key", { method: "DELETE" })
  )
  revalidatePath("/settings")
  return result
}

const INSTRUCTION_FIELDS = ["systemPrompt", "answerFormat", "note"]

const instructionsSchema = z
  .object({
    systemPrompt: z
      .string()
      .trim()
      .max(4000, { error: "Keep the system prompt under 4000 characters" }),
    answerFormat: z
      .string()
      .trim()
      .max(2000, { error: "Keep the answer format under 2000 characters" }),
    note: z
      .string()
      .trim()
      .max(200, { error: "Keep the note under 200 characters" }),
  })
  .refine((v) => v.systemPrompt || v.answerFormat, {
    error: "Write a system prompt, an answer format or both",
    path: ["systemPrompt"],
  })

export type InstructionsState = FormState & {
  saved?: { version: number; active: boolean }
}

/** Saves a new version of the answer instructions; "use" puts it into use straight away. */
export async function saveInstructions(
  _: InstructionsState,
  formData: FormData
): Promise<InstructionsState> {
  const values = formValues(formData, INSTRUCTION_FIELDS)
  const parsed = instructionsSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, values)
  }
  const activate = formData.get("intent") === "use"
  try {
    const history = await api<InstructionsHistory>("/api/answer-instructions", {
      method: "POST",
      body: { ...parsed.data, activate },
    })
    revalidatePath("/settings")
    return {
      saved: { version: history.versions[0].version, active: activate },
      values,
    }
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return { formError: error.message, values }
    }
    throw error
  }
}

/** Puts a saved version into use; activating an older one is how admins roll back. */
export async function activateInstructions(
  versionId: string
): Promise<ActionResult> {
  const result = await attempt(() =>
    api(`/api/answer-instructions/${encodeURIComponent(versionId)}/activate`, {
      method: "POST",
    })
  )
  revalidatePath("/settings")
  return result
}

/** Answers go back to Atlas's own instructions alone; the versions are kept. */
export async function turnOffInstructions(): Promise<ActionResult> {
  const result = await attempt(() =>
    api("/api/answer-instructions/off", { method: "POST" })
  )
  revalidatePath("/settings")
  return result
}

const fastModelSchema = z.object({
  fastModel: z
    .string()
    .trim()
    .max(100, { error: "Model names are at most 100 characters" }),
})

export type FastModelState = FormState & { saved?: AiSettings }

/** Sets the fast model for simple questions; an empty name turns it off. */
export async function saveFastModel(
  _: FastModelState,
  formData: FormData
): Promise<FastModelState> {
  const values = formValues(formData, ["fastModel"])
  const parsed = fastModelSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, values)
  }
  try {
    const saved = await api<AiSettings>("/api/ai-settings/fast-model", {
      method: "PUT",
      body: { model: parsed.data.fastModel || null },
    })
    revalidatePath("/settings")
    return { saved, values }
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return { formError: error.message, values }
    }
    throw error
  }
}

const FALLBACK_FIELDS = [
  "fallbackProvider",
  "fallbackModel",
  "fallbackBaseUrl",
  "fallbackKey",
]

const fallbackSchema = z.object({
  fallbackProvider: z.enum(["ANTHROPIC", "OPENAI", "DEEPSEEK", "OLLAMA"], {
    error: "Choose a provider",
  }),
  fallbackModel: z
    .string()
    .trim()
    .min(1, { error: "Enter a model name" })
    .max(100, { error: "Model names are at most 100 characters" }),
  fallbackBaseUrl: z.string().trim(),
  fallbackKey: z.string().trim(),
})

export type FallbackState = FormState & { saved?: AiSettings }

/**
 * Saves the fallback provider. Like the main model, an empty key keeps the stored one while the
 * provider stays the same.
 */
export async function saveFallback(
  _: FallbackState,
  formData: FormData
): Promise<FallbackState> {
  const values = formValues(formData, FALLBACK_FIELDS)
  const parsed = fallbackSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, { ...values, fallbackKey: "" })
  }
  const { fallbackProvider, fallbackModel, fallbackBaseUrl, fallbackKey } =
    parsed.data
  if (fallbackProvider === "OLLAMA" && !fallbackBaseUrl) {
    return {
      fieldErrors: { fallbackBaseUrl: ["Enter your Ollama server's address"] },
      values,
    }
  }
  try {
    const saved = await api<AiSettings>("/api/ai-settings/fallback", {
      method: "PUT",
      body: {
        provider: fallbackProvider,
        model: fallbackModel,
        baseUrl: fallbackProvider === "OLLAMA" ? fallbackBaseUrl : null,
        apiKey: fallbackKey || null,
      },
    })
    revalidatePath("/settings")
    return { saved, values: { ...values, fallbackKey: "" } }
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return {
        formError: error.message,
        values: { ...values, fallbackKey: "" },
      }
    }
    throw error
  }
}

/** Removes the fallback provider and its key. */
export async function clearFallback(): Promise<ActionResult> {
  const result = await attempt(() =>
    api("/api/ai-settings/fallback", { method: "DELETE" })
  )
  revalidatePath("/settings")
  return result
}
