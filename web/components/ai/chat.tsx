"use client"

import { ArrowUp, CircleAlert, Loader2, Settings, Square } from "lucide-react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import { useEffect, useRef, useState } from "react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import {
  describeProblem,
  problemCode,
  SETTINGS_PROBLEMS,
} from "@/lib/ai/problems"
import { readServerSentEvents } from "@/lib/ai/sse"
import type { Turn } from "@/lib/ai/turns"
import type { QueryAnswer } from "@/lib/api/types"

import { AnswerText } from "./answer-text"
import { CitationList } from "./citation-chip"
import { GroundingNote } from "./grounding-note"
import { ProviderLogo } from "./provider-logo"

type FinalEvent = QueryAnswer & {
  conversationId: string | null
  messageId: string | null
}

/**
 * A conversation: answers stream in as the model writes them, each [n] becomes a chip once the
 * answer is complete, and follow-ups are asked in the same conversation. Stop ends the answer
 * (and the model's work); a stopped answer isn't kept.
 */
export function Chat({
  workspaceName,
  canManageSettings,
  configured,
  conversationId: initialConversationId,
  initialTurns,
}: {
  workspaceName: string
  canManageSettings: boolean
  configured: boolean
  conversationId: string | null
  initialTurns: Turn[]
}) {
  const router = useRouter()
  const [turns, setTurns] = useState<Turn[]>(initialTurns)
  const [draft, setDraft] = useState("")
  const [streaming, setStreaming] = useState(false)
  const conversationId = useRef(initialConversationId)
  const controller = useRef<AbortController | null>(null)
  const nextId = useRef(0)
  const end = useRef<HTMLDivElement>(null)

  // The page moved to another conversation (the list, a link, a new chat): show its turns. The
  // conversation this chat just started, arriving in the address once saved, is not another one,
  // so nothing that's open (a source, a half-typed follow-up) is lost when it does.
  const [shownId, setShownId] = useState(initialConversationId)
  const [startedId, setStartedId] = useState<string | null>(null)
  if (initialConversationId !== shownId) {
    setShownId(initialConversationId)
    if (initialConversationId === null || initialConversationId !== startedId) {
      setTurns(initialTurns)
      setDraft("")
      setStartedId(null)
    }
  }
  useEffect(() => {
    if (conversationId.current !== initialConversationId) {
      controller.current?.abort()
      conversationId.current = initialConversationId
    }
  }, [initialConversationId])

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" })
  }, [turns])

  // Leaving the page stops an answer still being written.
  useEffect(() => () => controller.current?.abort(), [])

  function update(id: string, turn: Turn) {
    setTurns((all) => all.map((t) => (t.id === id ? turn : t)))
  }

  async function submit() {
    const question = draft.trim()
    if (!question || streaming) {
      return
    }
    const id = `new-${nextId.current++}`
    setTurns((all) => [...all, { id, question, status: "streaming", text: "" }])
    setDraft("")
    setStreaming(true)
    const abort = new AbortController()
    controller.current = abort
    let text = ""
    try {
      const response = await fetch("/ask/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          conversationId: conversationId.current ?? undefined,
        }),
        signal: abort.signal,
      })
      if (response.redirected) {
        // The session ended; the proxy sent this request to sign-in.
        window.location.assign(response.url)
        return
      }
      if (!response.ok || !response.body) {
        const body = await response.json().catch(() => ({}))
        update(id, {
          id,
          question,
          status: "failed",
          ...describeProblem(
            response.status,
            problemCode(body.type),
            body.detail
          ),
        })
        return
      }
      for await (const { event, data } of readServerSentEvents(response.body)) {
        if (event === "token") {
          text += (data as { text: string }).text
          update(id, { id, question, status: "streaming", text })
        } else if (event === "citations") {
          const final = data as FinalEvent
          update(id, { id, question, status: "answered", answer: final })
          if (final.conversationId && !conversationId.current) {
            conversationId.current = final.conversationId
            setStartedId(final.conversationId)
            // Keep the conversation in the address so a refresh reopens it, and list it.
            window.history.replaceState(
              null,
              "",
              `/ask?c=${final.conversationId}`
            )
            router.refresh()
          }
          return
        } else if (event === "error") {
          const problem = data as {
            type?: string
            status?: number
            detail?: string
          }
          update(id, {
            id,
            question,
            status: "failed",
            ...describeProblem(
              problem.status ?? 502,
              problemCode(problem.type),
              problem.detail
            ),
          })
          return
        }
      }
      // The stream ended without its citations event.
      update(id, {
        id,
        question,
        status: "failed",
        ...describeProblem(502),
      })
    } catch (error) {
      if (abort.signal.aborted) {
        update(id, { id, question, status: "stopped", text })
      } else {
        update(id, { id, question, status: "failed", ...describeProblem(503) })
        console.error(error)
      }
    } finally {
      controller.current = null
      setStreaming(false)
    }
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
            the passages they come from, and you can ask follow-up questions.
          </li>
        )}
        {turns.map((turn) => (
          <li key={turn.id} className="flex flex-col gap-3">
            <p className="max-w-[85%] self-end rounded-lg bg-primary px-4 py-2 whitespace-pre-wrap text-primary-foreground">
              {turn.question}
            </p>
            <TurnAnswer turn={turn} canManageSettings={canManageSettings} />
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
          aria-label="Your question"
          placeholder={
            turns.length > 0
              ? "Ask a follow-up question"
              : "Ask a question about your documents"
          }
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
              void submit()
            }
          }}
        />
        {streaming ? (
          <Button
            type="button"
            size="icon"
            variant="outline"
            className="size-12"
            aria-label="Stop answering"
            onClick={() => controller.current?.abort()}
          >
            <Square className="fill-current" aria-hidden />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="size-12"
            disabled={!draft.trim()}
            aria-label="Ask"
          >
            <ArrowUp aria-hidden />
          </Button>
        )}
      </form>
    </div>
  )
}

function TurnAnswer({
  turn,
  canManageSettings,
}: {
  turn: Turn
  canManageSettings: boolean
}) {
  switch (turn.status) {
    case "streaming":
      return turn.text ? (
        <div className="rounded-lg border bg-card p-4" aria-busy="true">
          <p className="leading-7 whitespace-pre-wrap">
            {turn.text}
            <span
              className="ml-0.5 inline-block h-4 w-2 animate-pulse bg-primary align-middle"
              aria-hidden
            />
          </p>
        </div>
      ) : (
        <p className="flex items-center gap-2 text-muted-foreground">
          <Loader2 className="size-4 animate-spin" aria-hidden />
          Reading the documents…
        </p>
      )
    case "stopped":
      return (
        <div className="flex flex-col gap-2 rounded-lg border border-dashed bg-card p-4">
          {turn.text && (
            <p className="leading-7 whitespace-pre-wrap text-muted-foreground">
              {turn.text}
            </p>
          )}
          <p className="text-sm text-muted-foreground">
            Stopped. This answer isn&apos;t saved.
          </p>
        </div>
      )
    case "answered":
      return <Answer answer={turn.answer} />
    case "failed":
      return SETTINGS_PROBLEMS.includes(turn.problem) ? (
        <NeedsModel
          canManageSettings={canManageSettings}
          message={turn.message}
        />
      ) : (
        <Alert variant="destructive" role="alert">
          <CircleAlert aria-hidden />
          <AlertDescription>{turn.message}</AlertDescription>
        </Alert>
      )
  }
}

function Answer({ answer }: { answer: QueryAnswer }) {
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <AnswerText text={answer.answer} citations={answer.citations} />
      <CitationList citations={answer.citations} />
      <GroundingNote grounding={answer.grounding} />
      {answer.provider && answer.model && (
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <ProviderLogo provider={answer.provider} className="size-3.5" />
          {answer.model}
        </p>
      )}
    </div>
  )
}

export function NeedsModel({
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
