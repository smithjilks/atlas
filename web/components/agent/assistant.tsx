"use client"

import {
  ArrowUp,
  CircleAlert,
  Database,
  FileSearch,
  Globe,
  Loader2,
  Square,
  TicketPlus,
  Wrench,
  type LucideIcon,
} from "lucide-react"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState } from "react"

import { AnswerText } from "@/components/ai/answer-text"
import { NeedsModel } from "@/components/ai/chat"
import { CitationList } from "@/components/ai/citation-chip"
import { GroundingNote } from "@/components/ai/grounding-note"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import {
  describeProblem,
  problemCode,
  SETTINGS_PROBLEMS,
  type AskProblem,
} from "@/lib/ai/problems"
import { readServerSentEvents } from "@/lib/ai/sse"
import type { AgentActivity, AgentAnswer } from "@/lib/api/types"

import { ApprovalCard } from "./approval-card"

type Run = {
  id: string
  question: string
  runId?: string
  activity: AgentActivity[]
  status: "working" | "waiting" | "deciding" | "answered" | "failed" | "stopped"
  waiting?: AgentActivity
  answer?: AgentAnswer
  problem?: AskProblem
  message?: string
}

const TOOLS: Record<string, { label: string; icon: LucideIcon }> = {
  search_documents: { label: "Searched the documents", icon: FileSearch },
  query_company_data: { label: "Queried company data", icon: Database },
  search_web: { label: "Searched the web", icon: Globe },
  create_jira_ticket: { label: "Jira ticket", icon: TicketPlus },
}

/**
 * The assistant: each question is a run that plans, calls tools (shown as they happen) and
 * answers with citations. A run that wants to create something pauses on an approval card.
 */
export function Assistant({
  workspaceName,
  canManageSettings,
  configured,
}: {
  workspaceName: string
  canManageSettings: boolean
  configured: boolean
}) {
  const router = useRouter()
  const [runs, setRuns] = useState<Run[]>([])
  const [draft, setDraft] = useState("")
  const [busy, setBusy] = useState(false)
  const controller = useRef<AbortController | null>(null)
  const nextId = useRef(0)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" })
  }, [runs])
  useEffect(() => () => controller.current?.abort(), [])

  function change(id: string, update: (run: Run) => Run) {
    setRuns((all) => all.map((r) => (r.id === id ? update(r) : r)))
  }

  function fail(id: string, status: number, type?: unknown, detail?: string) {
    change(id, (r) => ({
      ...r,
      status: "failed",
      ...describeProblem(status, problemCode(type), detail),
    }))
  }

  /** Follows one stream (a new run, or the rest of one after a decision) to its end. */
  async function follow(id: string, path: string, body: unknown) {
    setBusy(true)
    const abort = new AbortController()
    controller.current = abort
    let created = false
    try {
      const response = await fetch(path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: abort.signal,
      })
      if (response.redirected) {
        window.location.assign(response.url)
        return
      }
      if (!response.ok || !response.body) {
        const problem = await response.json().catch(() => ({}))
        fail(id, response.status, problem.type, problem.detail)
        return
      }
      for await (const { event, data } of readServerSentEvents(response.body)) {
        if (event === "run") {
          const { runId } = data as { runId: string }
          change(id, (r) => ({ ...r, runId }))
        } else if (event === "activity") {
          const entry = data as AgentActivity
          created ||=
            entry.tool === "create_jira_ticket" && entry.status === "done"
          change(id, (r) => ({
            ...r,
            status: "working",
            waiting: undefined,
            activity: [...r.activity, entry],
          }))
        } else if (event === "approval") {
          const entry = data as AgentActivity
          change(id, (r) => ({ ...r, status: "waiting", waiting: entry }))
          return
        } else if (event === "answer") {
          const answer = data as AgentAnswer
          change(id, (r) => ({ ...r, status: "answered", answer }))
          if (created) {
            router.refresh() // the tickets list
          }
          return
        } else if (event === "error") {
          const problem = data as {
            type?: string
            status?: number
            detail?: string
          }
          fail(id, problem.status ?? 502, problem.type, problem.detail)
          return
        }
      }
      fail(id, 502)
    } catch (error) {
      if (abort.signal.aborted) {
        change(id, (r) => ({ ...r, status: "stopped" }))
      } else {
        fail(id, 503)
        console.error(error)
      }
    } finally {
      controller.current = null
      setBusy(false)
    }
  }

  async function submit() {
    const question = draft.trim()
    if (!question || busy) {
      return
    }
    const id = `run-${nextId.current++}`
    setRuns((all) => [
      ...all,
      { id, question, activity: [], status: "working" },
    ])
    setDraft("")
    await follow(id, "/assistant/runs", { question })
  }

  async function decide(run: Run, approved: boolean) {
    if (!run.runId) {
      return
    }
    change(run.id, (r) => ({ ...r, status: "deciding" }))
    await follow(run.id, `/assistant/runs/${run.runId}/decision`, { approved })
  }

  const waiting = runs.some((r) => r.status === "waiting")
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4">
      {!configured && (
        <NeedsModel
          canManageSettings={canManageSettings}
          message="This workspace hasn't chosen an AI model yet."
        />
      )}
      <ol className="flex flex-1 flex-col gap-6" aria-live="polite">
        {runs.length === 0 && (
          <li className="py-12 text-center text-muted-foreground">
            Ask about {workspaceName}&apos;s documents and records together,
            like &ldquo;Who has more leave left than our policy lets them carry
            over?&rdquo; The assistant shows each step, and asks before it
            creates anything.
          </li>
        )}
        {runs.map((run) => (
          <li key={run.id} className="flex flex-col gap-3">
            <p className="max-w-[85%] self-end rounded-lg bg-primary px-4 py-2 whitespace-pre-wrap text-primary-foreground">
              {run.question}
            </p>
            <RunView
              run={run}
              canManageSettings={canManageSettings}
              onDecide={(approved) => void decide(run, approved)}
            />
          </li>
        ))}
      </ol>
      <div ref={end} />
      <form
        className="sticky bottom-0 flex items-end gap-2 bg-muted pt-2 pb-4"
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        <Textarea
          aria-label="Your request"
          placeholder={
            waiting
              ? "Approve or decline the ticket above first"
              : "Ask a question or ask for a ticket"
          }
          value={draft}
          maxLength={2000}
          rows={2}
          disabled={waiting}
          className="min-h-12 resize-none bg-card"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key === "Enter" &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault()
              void submit()
            }
          }}
        />
        {busy ? (
          <Button
            type="button"
            size="icon"
            variant="outline"
            className="size-12"
            aria-label="Stop"
            onClick={() => controller.current?.abort()}
          >
            <Square className="fill-current" aria-hidden />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="size-12"
            disabled={!draft.trim() || waiting}
            aria-label="Send"
          >
            <ArrowUp aria-hidden />
          </Button>
        )}
      </form>
    </div>
  )
}

function RunView({
  run,
  canManageSettings,
  onDecide,
}: {
  run: Run
  canManageSettings: boolean
  onDecide: (approved: boolean) => void
}) {
  return (
    <div className="flex flex-col gap-3">
      {run.activity.length > 0 && (
        <ol className="flex flex-col gap-1.5" aria-label="Steps">
          {run.activity.map((step) => (
            <Step key={step.callId} step={step} />
          ))}
        </ol>
      )}
      {(run.status === "working" || run.status === "deciding") && (
        <p className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          {run.status === "deciding" ? "Carrying on…" : "Working…"}
        </p>
      )}
      {run.waiting &&
        (run.status === "waiting" || run.status === "deciding") && (
          <ApprovalCard
            call={run.waiting}
            deciding={run.status === "deciding"}
            onDecide={onDecide}
          />
        )}
      {run.status === "answered" && run.answer && (
        <Answer answer={run.answer} />
      )}
      {run.status === "stopped" && (
        <p className="rounded-lg border border-dashed bg-card p-4 text-sm text-muted-foreground">
          Stopped.
        </p>
      )}
      {run.status === "failed" &&
        (run.problem && SETTINGS_PROBLEMS.includes(run.problem) ? (
          <NeedsModel
            canManageSettings={canManageSettings}
            message={run.message ?? ""}
          />
        ) : (
          <Alert variant="destructive" role="alert">
            <CircleAlert aria-hidden />
            <AlertDescription>{run.message}</AlertDescription>
          </Alert>
        ))}
    </div>
  )
}

function Step({ step }: { step: AgentActivity }) {
  const tool = TOOLS[step.tool] ?? { label: step.tool, icon: Wrench }
  const detail =
    typeof step.arguments.sql === "string"
      ? step.arguments.sql
      : typeof step.arguments.query === "string"
        ? step.arguments.query
        : typeof step.arguments.summary === "string"
          ? step.arguments.summary
          : null
  return (
    <li className="text-sm">
      <details className="group rounded-md border bg-card px-3 py-2">
        <summary className="flex cursor-pointer list-none items-center gap-2">
          <tool.icon className="size-4 text-muted-foreground" aria-hidden />
          <span className="font-medium text-heading">{tool.label}</span>
          {step.summary && (
            <span
              className={
                step.status === "failed" || step.status === "declined"
                  ? "text-destructive"
                  : "text-muted-foreground"
              }
            >
              · {step.summary}
            </span>
          )}
        </summary>
        {detail && (
          <pre className="mt-2 overflow-x-auto rounded bg-muted p-2 text-xs whitespace-pre-wrap">
            {detail}
          </pre>
        )}
      </details>
    </li>
  )
}

function Answer({ answer }: { answer: AgentAnswer }) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <AnswerText text={answer.answer} citations={answer.citations} />
      <CitationList citations={answer.citations} />
      <GroundingNote grounding={answer.grounding} />
      <p className="text-xs text-muted-foreground">
        {answer.steps} step{answer.steps === 1 ? "" : "s"} ·{" "}
        {answer.tokens.toLocaleString()} tokens
      </p>
    </div>
  )
}
