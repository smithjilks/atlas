"use client"

import { useTransition } from "react"
import { toast } from "sonner"

import {
  activateInstructions,
  turnOffInstructions,
} from "@/app/(app)/settings/actions"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import type { InstructionsHistory, InstructionVersion } from "@/lib/api/types"
import { formatRelative } from "@/lib/format"
import { lineDiff } from "@/lib/line-diff"
import { cn } from "@/lib/utils"

/** Every saved version, newest first, with who put which into use and when. */
export function InstructionsHistoryList({
  history,
}: {
  history: InstructionsHistory
}) {
  const [pending, startTransition] = useTransition()
  const active = history.versions.find((v) => v.id === history.activeId)
  const run = (
    work: () => Promise<{ ok: boolean; error?: string }>,
    done: string
  ) =>
    startTransition(async () => {
      const result = await work()
      if (result.ok) {
        toast.success(done)
      } else {
        toast.error(result.error)
      }
    })
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          {active
            ? `Answers use version ${active.version}.`
            : "Answers use Atlas's own instructions only."}
        </p>
        {active && (
          <Button
            variant="outline"
            size="sm"
            disabled={pending}
            onClick={() =>
              run(
                turnOffInstructions,
                "Turned off. Answers use Atlas's own instructions."
              )
            }
          >
            Turn off
          </Button>
        )}
      </div>
      <ol
        aria-label="Versions"
        className="flex flex-col divide-y rounded-md border"
      >
        {history.versions.map((version) => {
          const isActive = version.id === history.activeId
          const previous = history.versions.find(
            (v) => v.version < version.version
          )
          const compareWith = isActive ? previous : active
          return (
            <li
              key={version.id}
              aria-label={`Version ${version.version}`}
              className="flex flex-col gap-2 p-3 sm:flex-row sm:items-start sm:justify-between"
            >
              <div className="flex min-w-0 flex-col gap-1">
                <div className="flex items-center gap-2">
                  <span className="font-medium text-heading">
                    Version {version.version}
                  </span>
                  {isActive && <Badge>In use</Badge>}
                </div>
                {version.note && <p className="text-sm">{version.note}</p>}
                <p className="text-xs text-muted-foreground">
                  {version.createdBy?.name ?? "Someone"},{" "}
                  {formatRelative(version.createdAt)}
                </p>
              </div>
              <div className="flex shrink-0 gap-2">
                {compareWith && (
                  <CompareButton from={compareWith} to={version} />
                )}
                {!isActive && (
                  <Button
                    size="sm"
                    disabled={pending}
                    onClick={() =>
                      run(
                        () => activateInstructions(version.id),
                        `Answers use version ${version.version} now.`
                      )
                    }
                  >
                    Use this version
                  </Button>
                )}
              </div>
            </li>
          )
        })}
      </ol>
      {history.activations.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted-foreground">
            Activity
          </summary>
          <ul aria-label="Activity" className="mt-2 flex flex-col gap-1">
            {history.activations.map((a) => (
              <li key={`${a.activatedAt}-${a.versionId}`}>
                {a.version === null
                  ? "Turned off"
                  : `Version ${a.version} put into use`}{" "}
                by {a.activatedBy?.name ?? "someone"},{" "}
                <span className="text-muted-foreground">
                  {formatRelative(a.activatedAt)}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

function CompareButton({
  from,
  to,
}: {
  from: InstructionVersion
  to: InstructionVersion
}) {
  return (
    <Dialog>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm">
          Compare
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>
            Version {to.version} compared with version {from.version}
          </DialogTitle>
          <DialogDescription>
            Lines added in version {to.version} are marked +, lines removed −.
          </DialogDescription>
        </DialogHeader>
        <div className="flex max-h-[60vh] flex-col gap-4 overflow-y-auto">
          <Diff
            label="System prompt"
            before={from.systemPrompt}
            after={to.systemPrompt}
          />
          <Diff
            label="Answer format"
            before={from.answerFormat}
            after={to.answerFormat}
          />
        </div>
      </DialogContent>
    </Dialog>
  )
}

function Diff({
  label,
  before,
  after,
}: {
  label: string
  before: string
  after: string
}) {
  const lines = lineDiff(before, after)
  return (
    <section aria-label={label} className="flex flex-col gap-1">
      <h3 className="text-sm font-medium text-heading">{label}</h3>
      {before === after ? (
        <p className="text-sm text-muted-foreground">No changes.</p>
      ) : (
        <pre className="overflow-x-auto rounded-md border text-xs whitespace-pre-wrap">
          {lines.map((line, i) => (
            <div
              key={i}
              className={cn(
                "px-2 py-0.5",
                line.kind === "added" && "bg-primary/10",
                line.kind === "removed" && "bg-destructive/10 line-through"
              )}
            >
              <span aria-hidden className="mr-2 select-none">
                {line.kind === "added"
                  ? "+"
                  : line.kind === "removed"
                    ? "−"
                    : " "}
              </span>
              <span className="sr-only">
                {line.kind === "added"
                  ? "Added: "
                  : line.kind === "removed"
                    ? "Removed: "
                    : ""}
              </span>
              {line.text || " "}
            </div>
          ))}
        </pre>
      )}
    </section>
  )
}
