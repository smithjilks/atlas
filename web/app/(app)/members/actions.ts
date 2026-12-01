"use server"

import { revalidatePath } from "next/cache"
import { redirect } from "next/navigation"
import { z } from "zod"

import { attempt } from "@/lib/actions"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import { endSession } from "@/lib/auth/session-cookie"

const role = z.enum(["ADMIN", "EDITOR", "MEMBER"])

export async function changeRole(userId: string, newRole: string) {
  const result = await attempt(() =>
    api(`/api/members/${z.uuid().parse(userId)}`, {
      method: "PATCH",
      body: { role: role.parse(newRole) },
    })
  )
  revalidatePath("/members")
  return result
}

export async function removeMember(userId: string) {
  const result = await attempt(() =>
    api(`/api/members/${z.uuid().parse(userId)}`, { method: "DELETE" })
  )
  revalidatePath("/members")
  return result
}

/**
 * Leaves the current workspace. The token is scoped to it, so it stops working: the session ends
 * and signing in again lands in another workspace.
 */
export async function leaveWorkspace(workspaceName: string) {
  try {
    await api("/api/members/me", { method: "DELETE" })
  } catch (error) {
    if (error instanceof ApiError && error.status !== 401) {
      return { ok: false as const, error: error.message }
    }
    throw error
  }
  await endSession()
  redirect(`/sign-in?left=${encodeURIComponent(workspaceName.slice(0, 100))}`)
}
