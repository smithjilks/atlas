"use server"

import { revalidatePath } from "next/cache"

import { attempt, type ActionResult } from "@/lib/actions"
import { api } from "@/lib/api/client"

/** Loads (or reloads) the sample company records the assistant queries. Admins only. */
export async function loadSampleData(): Promise<ActionResult> {
  const result = await attempt(() =>
    api("/api/agent/sample-data", { method: "POST" })
  )
  revalidatePath("/assistant")
  return result
}
