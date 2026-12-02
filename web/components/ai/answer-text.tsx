import type { Citation } from "@/lib/api/types"

import { CitationChip } from "./citation-chip"

const MARKER = /\[(\d+)\]/g

/** An answer's text with each [n] it cites turned into a chip for that source. */
export function AnswerText({
  text,
  citations,
}: {
  text: string
  citations: Citation[]
}) {
  const byNumber = new Map(citations.map((c) => [c.number, c]))
  const parts: React.ReactNode[] = []
  let last = 0
  for (const match of text.matchAll(MARKER)) {
    const citation = byNumber.get(Number(match[1]))
    if (!citation) {
      continue
    }
    parts.push(text.slice(last, match.index))
    parts.push(
      <CitationChip
        key={`${match.index}-${citation.number}`}
        citation={citation}
      />
    )
    last = match.index + match[0].length
  }
  parts.push(text.slice(last))
  return <p className="leading-7 whitespace-pre-wrap">{parts}</p>
}
