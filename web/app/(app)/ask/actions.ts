"use server"

import { revalidatePath } from "next/cache"
import { z } from "zod"

import { attempt, type ActionResult } from "@/lib/actions"
import { api } from "@/lib/api/client"

/** Deletes one of the signed-in member's conversations. */
export async function deleteConversation(id: string): Promise<ActionResult> {
  const result = await attempt(() =>
    api(`/api/conversations/${z.uuid().parse(id)}`, { method: "DELETE" })
  )
  revalidatePath("/ask")
  return result
}
