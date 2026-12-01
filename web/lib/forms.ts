import type { z } from "zod"

/**
 * What a server action hands back to its form: per-field messages, a message for the whole form,
 * and the values to put back so a failed submit doesn't clear what the user typed.
 */
export type FormState = {
  fieldErrors?: Record<string, string[] | undefined>
  formError?: string
  values?: Record<string, string>
}

/** Field values from a form submission, as strings. */
export function formValues(
  formData: FormData,
  fields: string[]
): Record<string, string> {
  return Object.fromEntries(
    fields.map((field) => [field, String(formData.get(field) ?? "")])
  )
}

export function invalid(
  error: z.ZodError,
  values: Record<string, string>
): FormState {
  const fieldErrors: Record<string, string[]> = {}
  for (const issue of error.issues) {
    const field = String(issue.path[0] ?? "")
    ;(fieldErrors[field] ??= []).push(issue.message)
  }
  return { fieldErrors, values }
}

/** Only same-site paths, so a crafted ?next= can't send people to another site after sign-in. */
export function safeReturnPath(
  value: FormDataEntryValue | string | null | undefined
): string {
  const path = typeof value === "string" ? value : ""
  return path.startsWith("/") &&
    !path.startsWith("//") &&
    !path.startsWith("/\\")
    ? path
    : "/"
}
