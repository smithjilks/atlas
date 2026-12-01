"use server"

import { revalidatePath } from "next/cache"
import { z } from "zod"

import { attempt } from "@/lib/actions"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import { formValues, invalid, type FormState } from "@/lib/forms"

const inviteSchema = z.object({
  email: z.email({ error: "Enter a valid email address" }).trim().max(254),
  role: z.enum(["ADMIN", "EDITOR", "MEMBER"], { error: "Choose a role" }),
})

export type InviteState = FormState & { sentTo?: string }

export async function invite(
  _: InviteState,
  formData: FormData
): Promise<InviteState> {
  const values = formValues(formData, ["email", "role"])
  const parsed = inviteSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, values)
  }
  try {
    await api("/api/invitations", { method: "POST", body: parsed.data })
  } catch (error) {
    if (error instanceof ApiError && error.reason === "ALREADY_INVITED") {
      return {
        fieldErrors: {
          email: [
            "This address already has a pending invitation. Resend it from the list below.",
          ],
        },
        values,
      }
    }
    if (
      error instanceof ApiError &&
      error.status < 500 &&
      error.status !== 401
    ) {
      return { formError: error.message, values }
    }
    throw error
  }
  revalidatePath("/invitations")
  // Keep the chosen role for the next invite; clear the email.
  return {
    sentTo: parsed.data.email,
    values: { email: "", role: parsed.data.role },
  }
}

export async function resendInvitation(id: string) {
  const result = await attempt(() =>
    api(`/api/invitations/${z.uuid().parse(id)}/resend`, { method: "POST" })
  )
  revalidatePath("/invitations")
  return result
}

export async function cancelInvitation(id: string) {
  const result = await attempt(() =>
    api(`/api/invitations/${z.uuid().parse(id)}`, { method: "DELETE" })
  )
  revalidatePath("/invitations")
  return result
}
