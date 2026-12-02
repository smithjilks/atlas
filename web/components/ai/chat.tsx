"use client"

import { ArrowUp, CircleAlert, Loader2, Settings } from "lucide-react"
import Link from "next/link"
import { useEffect, useRef, useState, useTransition } from "react"

import { ask, type AskProblem } from "@/app/(app)/ask/actions"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import type { QueryAnswer } from "@/lib/api/types"

import { AnswerText } from "./answer-text"
import { CitationList } from "./citation-chip"
import { ProviderLogo } from "./provider-logo"

type Turn =
  | { id: number; question: string; status: "pending" }
  | { id: number; question: string; status: "answered"; answer: QueryAnswer }
  | {
      id: number
      question: string
      status: "failed"
      problem: AskProblem
      message: string
    }

/** Problems only an admin can fix in Settings. */
const SETTINGS_PROBLEMS: AskProblem[] = [
  "not_configured",
  "key_rejected",
  "model_not_found",
]

/**
 * Questions and cited answers, for this visit only: nothing is stored, and each question is
 * answered on its own from the workspace's documents.
 */
export function Chat({
  workspaceName,
  canManageSettings,
  configured,
}: {
  workspaceName: string
  canManageSettings: boolean
  configured: boolean
}) {
  const [turns, setTurns] = useState<Turn[]>([])
  const [draft, setDraft] = useState("")
  const [pending, startTransition] = useTransition()
  const nextId = useRef(0)
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" })
  }, [turns])

  function submit() {
    const question = draft.trim()
    if (!question || pending) {
      return
    }
    const id = nextId.current++
    setTurns((all) => [...all, { id, question, status: "pending" }])
    setDraft("")
    startTransition(async () => {
      const result = await ask(question)
      setTurns((all) =>
        all.map((turn) =>
          turn.id !== id
            ? turn
            : result.ok
              ? { id, question, status: "answered", answer: result.answer }
              : {
                  id,
                  question,
                  status: "failed",
                  problem: result.problem,
                  message: result.message,
                }
        )
      )
    })
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4">
      {!configured && (
        <NeedsModel
          canManageSettings={canManageSettings}
          message="This workspace hasn't chosen an AI model yet."
        />
      )}

      <ol className="flex flex-1 flex-col gap-6" aria-live="polite">
        {turns.length === 0 && (
          <li className="py-12 text-center text-muted-foreground">
            Ask anything about {workspaceName}&apos;s documents. Answers cite
            the passages they come from.
          </li>
        )}
        {turns.map((turn) => (
          <li key={turn.id} className="flex flex-col gap-3">
            <p className="max-w-[85%] self-end rounded-lg bg-primary px-4 py-2 whitespace-pre-wrap text-primary-foreground">
              {turn.question}
            </p>
            {turn.status === "pending" && (
              <p className="flex items-center gap-2 text-muted-foreground">
                <Loader2 className="size-4 animate-spin" aria-hidden />
                Reading the documents…
              </p>
            )}
            {turn.status === "answered" && <Answer answer={turn.answer} />}
            {turn.status === "failed" &&
              (SETTINGS_PROBLEMS.includes(turn.problem) ? (
                <NeedsModel
                  canManageSettings={canManageSettings}
                  message={turn.message}
                />
              ) : (
                <Alert variant="destructive" role="alert">
                  <CircleAlert aria-hidden />
                  <AlertDescription>{turn.message}</AlertDescription>
                </Alert>
              ))}
          </li>
        ))}
      </ol>
      <div ref={end} />

      <form
        className="sticky bottom-0 flex items-end gap-2 bg-muted pt-2 pb-4"
        onSubmit={(event) => {
          event.preventDefault()
          submit()
        }}
      >
        <Textarea
          aria-label="Your question"
          placeholder="Ask a question about your documents"
          value={draft}
          maxLength={2000}
          rows={2}
          className="min-h-12 resize-none bg-card"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends; Shift+Enter starts a new line.
            if (
              event.key === "Enter" &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault()
              submit()
            }
          }}
        />
        <Button
          type="submit"
          size="icon"
          className="size-12"
          disabled={pending || !draft.trim()}
          aria-label="Ask"
        >
          {pending ? (
            <Loader2 className="animate-spin" aria-hidden />
          ) : (
            <ArrowUp aria-hidden />
          )}
        </Button>
      </form>
    </div>
  )
}

function Answer({ answer }: { answer: QueryAnswer }) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <AnswerText text={answer.answer} citations={answer.citations} />
      <CitationList citations={answer.citations} />
      {answer.provider && answer.model && (
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ProviderLogo provider={answer.provider} className="size-3.5" />
          {answer.model}
        </p>
      )}
    </div>
  )
}

function NeedsModel({
  canManageSettings,
  message,
}: {
  canManageSettings: boolean
  message: string
}) {
  return (
    <Alert role="alert">
      <Settings aria-hidden />
      <AlertTitle>{message}</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2">
        {canManageSettings ? (
          <>
            <span>
              Choose a provider and model, and add your API key, in Settings.
            </span>
            <Button asChild size="sm">
              <Link href="/settings">Open settings</Link>
            </Button>
          </>
        ) : (
          <span>Ask a workspace admin to set up the AI model in Settings.</span>
        )}
      </AlertDescription>
    </Alert>
  )
}
