"use server"

import { revalidatePath } from "next/cache"
import { redirect } from "next/navigation"
import { z } from "zod"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { Session } from "@/lib/api/types"
import { storeToken } from "@/lib/auth/session-cookie"
import { formValues, invalid, type FormState } from "@/lib/forms"

const token = z.string().min(1).max(200)

/** Accepts as the signed-in user; the new token is scoped to the workspace joined. */
export async function acceptInvitation(
  _: FormState,
  formData: FormData
): Promise<FormState> {
  try {
    const session = await api<Session>("/api/auth/accept-invitation", {
      method: "POST",
      body: { token: token.parse(formData.get("token")) },
    })
    await storeToken(session.accessToken!, session.expiresAt)
  } catch (error) {
    if (
      error instanceof ApiError &&
      error.status !== 401 &&
      error.status < 500
    ) {
      return { formError: error.message }
    }
    throw error
  }
  revalidatePath("/", "layout")
  redirect("/")
}

const signUpSchema = z.object({
  displayName: z
    .string()
    .trim()
    .min(1, { error: "Enter your name" })
    .max(100, { error: "Use at most 100 characters" }),
  password: z
    .string()
    .refine((value) => [...value].length >= 8, {
      error: "Use at least 8 characters",
    })
    .refine((value) => new TextEncoder().encode(value).length <= 72, {
      error: "That password is too long",
    }),
})

/** Creates an account from the invite: the email is the invited one, and the account joins straight away. */
export async function signUpWithInvitation(
  _: FormState,
  formData: FormData
): Promise<FormState> {
  const values = formValues(formData, [
    "displayName",
    "password",
    "email",
    "token",
  ])
  const parsed = signUpSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, { displayName: values.displayName })
  }
  try {
    const session = await api<Session>("/api/auth/sign-up", {
      method: "POST",
      body: {
        ...parsed.data,
        email: values.email,
        invitationToken: token.parse(values.token),
      },
      anonymous: true,
    })
    await storeToken(session.accessToken!, session.expiresAt)
  } catch (error) {
    if (error instanceof ApiError && error.status === 409 && !error.reason) {
      return {
        formError:
          "An account with this email already exists. Sign in to accept the invitation.",
        values: { displayName: values.displayName },
      }
    }
    if (error instanceof ApiError && error.status < 500) {
      return {
        formError: error.message,
        values: { displayName: values.displayName },
      }
    }
    throw error
  }
  revalidatePath("/", "layout")
  redirect("/")
}
