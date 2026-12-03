/** Shapes returned by the Atlas API (core, through the gateway). */

export type Permission =
  | "ASK"
  | "DOCUMENTS_READ"
  | "DOCUMENTS_WRITE"
  | "MEMBERS_MANAGE"
  | "TENANT_MANAGE"
  | "SETTINGS_MANAGE"

export type Role = "ADMIN" | "EDITOR" | "MEMBER"

export type User = {
  id: string
  email: string
  displayName: string
}

export type TenantMembership = {
  id: string
  name: string
  role: Role
  permissions: Permission[]
}

/** Returned by sign-up, sign-in, tenant switching and GET /api/auth/session. */
export type Session = {
  accessToken?: string
  tokenType?: string
  expiresAt?: string
  /** Only when a sign-in starts or is refreshed; switching tenant keeps the current one. */
  refreshToken?: string
  refreshTokenExpiresAt?: string
  user: User
  tenant?: TenantMembership
  tenants: TenantMembership[]
}

export type Member = {
  userId: string
  email: string
  displayName: string
  role: Role
  joinedAt: string
}

export type Invitation = {
  id: string
  email: string
  role: Role
  createdAt: string
  expiresAt: string
}

export type InvitationPreview = {
  tenantName: string
  email: string
  role: Role
  status: "PENDING" | "EXPIRED" | "ACCEPTED"
}

/** UPLOADED while the ingestion worker is still on it. */
export type DocumentStatus = "UPLOADED" | "PARSED" | "FAILED"

export type AtlasDocument = {
  id: string
  filename: string
  contentType: string
  sizeBytes: number
  status: DocumentStatus
  failureReason: string | null
  /** Pages found, once a PDF is parsed. */
  pageCount?: number | null
  createdAt: string
  updatedAt: string
}

export type AiProvider = "ANTHROPIC" | "OPENAI" | "DEEPSEEK" | "OLLAMA"

/** The workspace's model. The API key never comes back; only its last characters. */
export type AiSettings = {
  provider: AiProvider
  model: string
  baseUrl: string | null
  hasApiKey: boolean
  apiKeyHint: string | null
  /** The workspace's own web search key, for the assistant. */
  hasSearchKey: boolean
  searchKeyHint: string | null
  updatedAt: string
}

/** A source an answer cites as [number]. */
export type Citation = {
  number: number
  documentId: string
  filename: string
  headingPath: string[]
  pages: number[]
  snippet: string
}

/** How well an answer's cited sentences are supported by their sources (null: not checked). */
export type Grounding = {
  checked: number
  supported: number
  unsupported: string[]
  contradicted: string[]
}

export type QueryAnswer = {
  answer: string
  citations: Citation[]
  model: string | null
  provider: AiProvider | null
  grounding?: Grounding | null
}

export type ConversationSummary = {
  id: string
  title: string
  createdAt: string
  updatedAt: string
}

export type ConversationMessage = {
  id: string
  role: "USER" | "ASSISTANT"
  content: string
  /** The sources an answer cites; null for questions. */
  citations: Citation[] | null
  model: string | null
  provider: AiProvider | null
  createdAt: string
}

export type Conversation = ConversationSummary & {
  messages: ConversationMessage[]
}

/** One tool call in an assistant run, as the member sees it. */
export type AgentActivity = {
  callId: string
  tool: string
  arguments: Record<string, unknown>
  status: "done" | "failed" | "declined" | "waiting"
  summary: string
}

export type AgentAnswer = {
  answer: string
  citations: Citation[]
  /** Why the run ended early, if it did. */
  stopped: "step_limit" | "token_budget" | null
  steps: number
  tokens: number
  grounding?: Grounding | null
}

/** A ticket in the mock Jira the assistant files into. */
export type AgentTicket = {
  key: string
  summary: string
  description: string
  priority: "Low" | "Medium" | "High"
  createdAt: string
}

/** Something the guardrails stopped, for admins. */
export type GuardEvent = {
  id: string
  userId: string | null
  stage: "question" | "excerpt" | "web" | "answer"
  action: "blocked" | "withheld"
  layer: "rules" | "classifier" | "policy"
  reason: string
  sample: string
  createdAt: string
}

/** Someone named in a history; null name when they've since left. */
export type HistoryPerson = { id: string; name: string }

/** One version of the workspace's answer instructions. Versions never change once saved. */
export type InstructionVersion = {
  id: string
  version: number
  systemPrompt: string
  answerFormat: string
  note: string
  createdBy: HistoryPerson | null
  createdAt: string
}

/** A version put into use (versionId null: instructions turned off). */
export type InstructionActivation = {
  versionId: string | null
  version: number | null
  activatedBy: HistoryPerson | null
  activatedAt: string
}

export type InstructionsHistory = {
  activeId: string | null
  versions: InstructionVersion[]
  activations: InstructionActivation[]
}
