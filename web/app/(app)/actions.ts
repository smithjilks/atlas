"use server"

import { revalidatePath } from "next/cache"
import { redirect } from "next/navigation"
import { z } from "zod"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { Session, TenantMembership } from "@/lib/api/types"
import { storeToken } from "@/lib/auth/session-cookie"
import { formValues, invalid, type FormState } from "@/lib/forms"

/** Tokens are scoped to one tenant, so switching gets a new token for the chosen one. */
async function enterTenant(tenantId: string) {
  const session = await api<Session>("/api/auth/switch-tenant", {
    method: "POST",
    body: { tenantId },
  })
  await storeToken(session.accessToken!, session.expiresAt)
}

export async function switchTenant(formData: FormData) {
  const tenantId = z.uuid().parse(formData.get("tenantId"))
  await enterTenant(tenantId)
  revalidatePath("/", "layout")
  redirect("/")
}

const tenantSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { error: "Give your workspace a name" })
    .max(100, { error: "Use at most 100 characters" }),
})

/** Creates a tenant (the creator becomes its admin) and switches to it. */
export async function createTenant(
  _: FormState,
  formData: FormData
): Promise<FormState> {
  const values = formValues(formData, ["name"])
  const parsed = tenantSchema.safeParse(values)
  if (!parsed.success) {
    return invalid(parsed.error, values)
  }
  try {
    const tenant = await api<TenantMembership>("/api/tenants", {
      method: "POST",
      body: parsed.data,
    })
    await enterTenant(tenant.id)
  } catch (error) {
    if (error instanceof ApiError && error.status === 400) {
      return { formError: error.message, values }
    }
    throw error
  }
  revalidatePath("/", "layout")
  redirect("/")
}
