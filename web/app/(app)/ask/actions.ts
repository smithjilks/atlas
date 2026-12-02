"use server"

import { redirect } from "next/navigation"
import { z } from "zod"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { QueryAnswer } from "@/lib/api/types"

/** Problems the person asking can act on (or pass on to an admin). */
export type AskProblem =
  | "not_configured"
  | "key_rejected"
  | "model_not_found"
  | "busy"
  | "unavailable"
  | "refused"
  | "invalid"
  | "failed"

export type AskResult =
  | { ok: true; answer: QueryAnswer }
  | { ok: false; problem: AskProblem; message: string }

const question = z
  .string()
  .trim()
  .min(1, { error: "Type a question." })
  .max(2000, { error: "Questions are at most 2,000 characters." })

/** Asks the AI service, through the gateway, to answer from the workspace's documents. */
export async function ask(text: string): Promise<AskResult> {
  const parsed = question.safeParse(text)
  if (!parsed.success) {
    return {
      ok: false,
      problem: "invalid",
      message: parsed.error.issues[0].message,
    }
  }
  try {
    const answer = await api<QueryAnswer>("/api/query", {
      method: "POST",
      body: { question: parsed.data },
    })
    return { ok: true, answer }
  } catch (error) {
    if (!(error instanceof ApiError)) {
      throw error
    }
    if (error.status === 401) {
      redirect("/session/end")
    }
    return { ok: false, ...problem(error) }
  }
}

function problem(error: ApiError): { problem: AskProblem; message: string } {
  switch (error.reason) {
    case "ai_not_configured":
      return {
        problem: "not_configured",
        message: "This workspace hasn't chosen an AI model yet.",
      }
    case "model_key_rejected":
      return {
        problem: "key_rejected",
        message: "The model provider rejected this workspace's API key.",
      }
    case "model_not_found":
      return {
        problem: "model_not_found",
        message:
          "The model provider doesn't have the model this workspace uses.",
      }
    case "model_rate_limited":
      return {
        problem: "busy",
        message:
          "The model provider is limiting this workspace's requests. Try again in a minute.",
      }
    case "model_refused":
      return {
        problem: "refused",
        message: "The model declined to answer that question.",
      }
    case "model_unreachable":
      return {
        problem: "unavailable",
        message: "Atlas couldn't reach the model provider. Try again shortly.",
      }
  }
  if (error.status === 429) {
    return {
      problem: "busy",
      message: "You're asking faster than Atlas allows. Wait a few seconds.",
    }
  }
  if (error.status === 422 || error.status === 400) {
    return { problem: "invalid", message: error.message }
  }
  if (error.status === 502 || error.status === 503 || error.status === 504) {
    return {
      problem: "unavailable",
      message: "Atlas can't answer questions right now. Try again shortly.",
    }
  }
  return { problem: "failed", message: error.message }
}
