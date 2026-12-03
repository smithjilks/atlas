import { TriangleAlert } from "lucide-react"

import type { Grounding } from "@/lib/api/types"

/**
 * Shown under an answer when some cited sentences aren't supported by the sources they cite, as
 * judged by a language-inference model. A prompt to check the sources, not a verdict.
 */
export function GroundingNote({ grounding }: { grounding?: Grounding | null }) {
  if (!grounding || grounding.unsupported.length === 0) {
    return null
  }
  const count = grounding.unsupported.length
  return (
    <details className="rounded-md border border-dashed px-3 py-2 text-sm text-muted-foreground">
      <summary className="flex cursor-pointer list-none items-center gap-2">
        <TriangleAlert className="size-4 text-destructive" aria-hidden />
        {count} of {grounding.checked} cited{" "}
        {grounding.checked === 1 ? "statement isn't" : "statements aren't"}{" "}
        clearly supported by {count === 1 ? "its source" : "their sources"}.
        Check before relying on {count === 1 ? "it" : "them"}.
      </summary>
      <ul className="mt-2 list-disc pl-5">
        {grounding.unsupported.map((sentence) => (
          <li key={sentence}>
            {sentence}
            {grounding.contradicted.includes(sentence) &&
              " (the source says otherwise)"}
          </li>
        ))}
      </ul>
    </details>
  )
}
