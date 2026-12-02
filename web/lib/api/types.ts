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

export type QueryAnswer = {
  answer: string
  citations: Citation[]
  model: string | null
  provider: AiProvider | null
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
