"use client"

import { Trash2 } from "lucide-react"
import { useActionState, useEffect, useTransition } from "react"
import { toast } from "sonner"

import {
  clearSearchKey,
  saveSearchKey,
  type SearchKeyState,
} from "@/app/(app)/settings/actions"
import { FormAlert } from "@/components/auth/form-alert"
import { FormField } from "@/components/auth/form-field"
import { SubmitButton } from "@/components/auth/submit-button"
import { ConfirmButton } from "@/components/team/confirm-button"
import { Button } from "@/components/ui/button"

/** The workspace's Tavily key, which gives the assistant web search. */
export function SearchKeyForm({ hint }: { hint: string | null }) {
  const [state, action] = useActionState<SearchKeyState, FormData>(
    saveSearchKey,
    {}
  )
  const [pending, startTransition] = useTransition()
  useEffect(() => {
    if (state.saved) {
      toast.success("Saved. The assistant can search the web.")
    }
  }, [state.saved])
  const current = state.saved ? state.saved.searchKeyHint : hint
  return (
    <form action={action} noValidate className="flex flex-col gap-4">
      <FormAlert message={state.formError} />
      <FormField
        // Clears the field once a key is saved.
        key={current ?? "none"}
        name="searchKey"
        label="Tavily API key"
        type="password"
        autoComplete="off"
        spellCheck={false}
        placeholder={current ? `Saved key ending in ${current}` : "tvly-…"}
        description="Stored encrypted. Atlas never shows it again, only its last 4 characters."
        errors={state.fieldErrors?.searchKey}
      />
      <div className="flex flex-wrap gap-2">
        <SubmitButton>{current ? "Replace key" : "Save key"}</SubmitButton>
        {current && (
          <ConfirmButton
            trigger={
              <Button type="button" variant="outline" disabled={pending}>
                <Trash2 aria-hidden />
                Remove key
              </Button>
            }
            title="Remove the web search key?"
            description="The assistant stops searching the web, unless your Atlas server has a key of its own."
            confirmLabel="Remove"
            onConfirm={() =>
              startTransition(async () => {
                const result = await clearSearchKey()
                if (result.ok) {
                  toast.success("Search key removed.")
                } else {
                  toast.error(result.error)
                }
              })
            }
          />
        )}
      </div>
    </form>
  )
}
