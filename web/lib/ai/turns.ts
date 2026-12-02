import type { AskProblem } from "@/lib/ai/problems"
import type { ConversationMessage, QueryAnswer } from "@/lib/api/types"

/** A question and what became of it, as the chat shows it. */
export type Turn =
  | { id: string; question: string; status: "streaming"; text: string }
  | { id: string; question: string; status: "stopped"; text: string }
  | { id: string; question: string; status: "answered"; answer: QueryAnswer }
  | {
      id: string
      question: string
      status: "failed"
      problem: AskProblem
      message: string
    }

/** A saved conversation's messages (question, answer, question, ...) as turns. */
export function turnsFrom(messages: ConversationMessage[]): Turn[] {
  const turns: Turn[] = []
  for (let i = 0; i < messages.length; i++) {
    const question = messages[i]
    const answer = messages[i + 1]
    if (question.role !== "USER" || answer?.role !== "ASSISTANT") {
      continue
    }
    turns.push({
      id: question.id,
      question: question.content,
      status: "answered",
      answer: {
        answer: answer.content,
        citations: answer.citations ?? [],
        model: answer.model,
        provider: answer.provider,
      },
    })
    i++
  }
  return turns
}
