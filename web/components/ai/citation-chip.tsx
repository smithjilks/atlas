"use client"

import { FileText } from "lucide-react"

import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover"
import type { Citation } from "@/lib/api/types"

export function pagesLabel(pages: number[]) {
  if (pages.length === 0) {
    return null
  }
  const first = pages[0]
  const last = pages[pages.length - 1]
  return first === last ? `page ${first}` : `pages ${first}–${last}`
}

/** A [n] marker in an answer: opens the passage it cites. */
export function CitationChip({ citation }: { citation: Citation }) {
  const pages = pagesLabel(citation.pages)
  return (
    <Popover>
      <PopoverTrigger
        className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-md bg-accent px-1 align-baseline text-xs font-bold text-accent-foreground hover:bg-primary hover:text-primary-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        aria-label={`Source ${citation.number}: ${citation.filename}`}
      >
        {citation.number}
      </PopoverTrigger>
      <PopoverContent className="w-80" align="start">
        <CitationDetail citation={citation} pages={pages} />
      </PopoverContent>
    </Popover>
  )
}

function CitationDetail({
  citation,
  pages,
}: {
  citation: Citation
  pages: string | null
}) {
  return (
    <div className="flex flex-col gap-2 text-sm">
      <div className="flex items-start gap-2">
        <FileText className="mt-0.5 size-4 shrink-0 text-primary" aria-hidden />
        <div className="min-w-0">
          <p className="truncate font-bold text-heading">{citation.filename}</p>
          {(citation.headingPath.length > 0 || pages) && (
            <p className="text-muted-foreground">
              {[citation.headingPath.join(" › "), pages]
                .filter(Boolean)
                .join(" · ")}
            </p>
          )}
        </div>
      </div>
      <blockquote className="border-l-2 pl-3 text-muted-foreground">
        {citation.snippet}
      </blockquote>
    </div>
  )
}

/** The list of sources under an answer, each with the same detail as its chip. */
export function CitationList({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) {
    return null
  }
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-bold text-heading">Sources</p>
      <ol className="flex flex-wrap gap-2">
        {citations.map((citation) => (
          <li key={citation.number}>
            <Popover>
              <PopoverTrigger className="inline-flex max-w-72 items-center gap-2 rounded-full border px-3 py-1 text-sm hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
                <span className="font-bold text-primary">
                  {citation.number}
                </span>
                <span className="truncate">{citation.filename}</span>
                {pagesLabel(citation.pages) && (
                  <span className="shrink-0 text-muted-foreground">
                    {pagesLabel(citation.pages)}
                  </span>
                )}
              </PopoverTrigger>
              <PopoverContent className="w-80" align="start">
                <CitationDetail
                  citation={citation}
                  pages={pagesLabel(citation.pages)}
                />
              </PopoverContent>
            </Popover>
          </li>
        ))}
      </ol>
    </div>
  )
}
