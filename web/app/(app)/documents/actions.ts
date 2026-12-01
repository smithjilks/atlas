"use server"

import { revalidatePath } from "next/cache"
import { redirect } from "next/navigation"

import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { AtlasDocument } from "@/lib/api/types"

export type UploadResult =
  | { ok: true; filename: string; duplicate: boolean }
  | { ok: false; error: string }

/**
 * Sends one file to core. Core answers 201 for a new document and 200 when the workspace already
 * has a file with the same contents; either way the list shows it.
 */
export async function uploadDocument(
  formData: FormData
): Promise<UploadResult> {
  const file = formData.get("file")
  if (!(file instanceof File) || file.size === 0) {
    return { ok: false, error: "Choose a file to upload." }
  }
  const body = new FormData()
  body.append("file", file, file.name)
  const existing = new Set(
    (await api<AtlasDocument[]>("/api/documents")).map(
      (document) => document.id
    )
  )
  try {
    const document = await api<AtlasDocument>("/api/documents", {
      method: "POST",
      body,
    })
    revalidatePath("/documents")
    return {
      ok: true,
      filename: document.filename,
      duplicate: existing.has(document.id),
    }
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401) {
        redirect("/session/end")
      }
      return { ok: false, error: uploadError(error) }
    }
    throw error
  }
}

function uploadError(error: ApiError) {
  switch (error.status) {
    case 413:
      return "That file is over the 50 MB limit."
    case 415:
      return "Atlas reads PDF, Word (.docx) and HTML files."
    case 403:
      return "You can't upload documents in this workspace."
    default:
      return error.message
  }
}
