"use server"

import { redirect } from "next/navigation"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { Session } from "@/lib/api/types"
import { signInSchema, signUpSchema } from "@/lib/auth/schemas"
import { clearToken, storeToken } from "@/lib/auth/session-cookie"
import {
  formValues,
  invalid,
  safeReturnPath,
  type FormState,
} from "@/lib/forms"

export async function signIn(
  _: FormState,
  formData: FormData
): Promise<FormState> {
  const values = formValues(formData, ["email", "password"])
  const parsed = signInSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, { email: values.email })
  }
  try {
    const session = await api<Session>("/api/auth/sign-in", {
      method: "POST",
      body: parsed.data,
      anonymous: true,
    })
    await storeToken(session.accessToken!, session.expiresAt)
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      return {
        formError: "That email and password don't match an account.",
        values: { email: values.email },
      }
    }
    throw error
  }
  redirect(safeReturnPath(formData.get("next")))
}

export async function signUp(
  _: FormState,
  formData: FormData
): Promise<FormState> {
  const values = formValues(formData, ["displayName", "email", "password"])
  const parsed = signUpSchema.safeParse(values)
  const kept = { displayName: values.displayName, email: values.email }
  if (!parsed.success) {
    return invalid(parsed.error, kept)
  }
  try {
    const session = await api<Session>("/api/auth/sign-up", {
      method: "POST",
      body: parsed.data,
      anonymous: true,
    })
    await storeToken(session.accessToken!, session.expiresAt)
  } catch (error) {
    if (error instanceof ApiError && error.status === 409) {
      return {
        fieldErrors: {
          email: [
            "An account with this email already exists. Sign in instead.",
          ],
        },
        values: kept,
      }
    }
    if (error instanceof ApiError && error.status === 400) {
      return { formError: error.message, values: kept }
    }
    throw error
  }
  // New accounts belong to no tenant yet; the app sends them on to create one.
  redirect(safeReturnPath(formData.get("next")))
}

/** Signs out; a form may pass `next` to come back somewhere after signing in again. */
export async function signOut(formData?: FormData) {
  await clearToken()
  const next = safeReturnPath(formData?.get("next"))
  redirect(
    next === "/" ? "/sign-in" : `/sign-in?next=${encodeURIComponent(next)}`
  )
}
