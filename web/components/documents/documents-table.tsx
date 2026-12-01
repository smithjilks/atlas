"use client"

import { FileCode2, FileText, FileType2 } from "lucide-react"
import { useState } from "react"

import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import type { AtlasDocument, DocumentStatus as Status } from "@/lib/api/types"
import { formatBytes, formatDate } from "@/lib/format"

import { DocumentStatus } from "./document-status"

type Filter = "ALL" | Status

const FILTERS: { value: Filter; label: string }[] = [
  { value: "ALL", label: "All" },
  { value: "PARSED", label: "Ready" },
  { value: "UPLOADED", label: "Processing" },
  { value: "FAILED", label: "Failed" },
]

/** The workspace's documents, newest first, filtered by status with tabs as in the Figma kit. */
export function DocumentsTable({ documents }: { documents: AtlasDocument[] }) {
  const [filter, setFilter] = useState<Filter>("ALL")
  const count = (value: Filter) =>
    value === "ALL"
      ? documents.length
      : documents.filter((document) => document.status === value).length
  const shown =
    filter === "ALL"
      ? documents
      : documents.filter((document) => document.status === filter)

  return (
    <div className="flex flex-col">
      <div className="overflow-x-auto border-b p-3">
        <Tabs
          value={filter}
          onValueChange={(value) => setFilter(value as Filter)}
        >
          <TabsList>
            {FILTERS.map(({ value, label }) => (
              <TabsTrigger key={value} value={value} className="px-3">
                {label}
                <span className="text-primary tabular-nums">
                  ({count(value)})
                </span>
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </div>
      <Table>
        <TableHeader className="bg-secondary">
          <TableRow className="hover:bg-transparent">
            <TableHead className="h-12 px-4 font-bold text-secondary-foreground">
              Name
            </TableHead>
            <TableHead className="w-32 font-bold text-secondary-foreground">
              Status
            </TableHead>
            <TableHead className="hidden w-20 font-bold text-secondary-foreground sm:table-cell">
              Pages
            </TableHead>
            <TableHead className="hidden w-32 pr-4 font-bold text-secondary-foreground md:table-cell">
              Uploaded
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.length === 0 && (
            <TableRow className="hover:bg-transparent">
              <TableCell
                colSpan={4}
                className="py-10 text-center text-muted-foreground"
              >
                {documents.length === 0
                  ? "No documents yet. Upload one to get started."
                  : "No documents with this status."}
              </TableCell>
            </TableRow>
          )}
          {shown.map((document) => (
            <TableRow key={document.id} data-status={document.status}>
              <TableCell className="max-w-56 px-4 py-3 whitespace-normal md:max-w-none">
                <div className="flex items-start gap-3">
                  <FileIcon contentType={document.contentType} />
                  <div className="min-w-0">
                    <p
                      className="truncate font-medium text-heading"
                      title={document.filename}
                    >
                      {document.filename}
                    </p>
                    <p className="text-sm text-muted-foreground">
                      {formatBytes(document.sizeBytes)}
                    </p>
                    {document.status === "FAILED" && document.failureReason && (
                      <p className="mt-1 line-clamp-2 text-sm text-destructive">
                        {friendlyReason(document.failureReason)}
                      </p>
                    )}
                  </div>
                </div>
              </TableCell>
              <TableCell className="pt-4 align-top">
                <DocumentStatus status={document.status} />
              </TableCell>
              <TableCell className="hidden pt-4 align-top text-muted-foreground tabular-nums sm:table-cell">
                {document.pageCount ?? "—"}
              </TableCell>
              <TableCell className="hidden pt-4 pr-4 align-top text-muted-foreground md:table-cell">
                {formatDate(document.createdAt)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function FileIcon({ contentType }: { contentType: string }) {
  const Icon = contentType.includes("html")
    ? FileCode2
    : contentType.includes("word")
      ? FileType2
      : FileText
  return (
    <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-secondary text-primary">
      <Icon className="size-5" aria-hidden />
    </span>
  )
}

/**
 * The worker's reasons come from the parser and name the file and its hash; the first clause
 * after the filename is the useful part.
 */
function friendlyReason(reason: string) {
  const parsed = reason.replace(/^[^:]+:\s*/, "").split(/:\s/)[0]
  if (/could not load|failed to load|corrupt|not a valid/i.test(parsed)) {
    return "Atlas couldn't read this file. It may be damaged or password-protected."
  }
  if (/no text/i.test(parsed)) {
    return "No text was found in this file. Scanned documents aren't supported yet."
  }
  return parsed
}
