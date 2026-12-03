"use server"

import { revalidatePath } from "next/cache"
import { z } from "zod"

import { attempt, type ActionResult } from "@/lib/actions"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { AiSettings } from "@/lib/api/types"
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
