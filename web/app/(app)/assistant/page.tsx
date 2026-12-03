import type { Metadata } from "next"

import { PageHeader } from "@/components/app/page-header"
import { Assistant } from "@/components/agent/assistant"
import { SampleDataButton } from "@/components/agent/sample-data-button"
import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { api } from "@/lib/api/client"
import type { AgentTicket, AiSettings } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Assistant · Atlas" }

export default async function AssistantPage() {
  const session = await requireTenantSession("/assistant")
  const isAdmin = can(session, "SETTINGS_MANAGE")
  const [settings, sample, tickets] = await Promise.all([
    api<AiSettings | undefined>("/api/ai-settings"),
    api<{ loaded: boolean }>("/api/agent/sample-data"),
    api<AgentTicket[]>("/api/agent/tickets"),
  ])
  return (
    <>
      <PageHeader title="Assistant" />
      <div className="flex flex-1 gap-6 p-4 md:p-6">
        <Assistant
          workspaceName={session.tenant.name}
          canManageSettings={isAdmin}
          configured={Boolean(settings)}
        />
        <aside className="sticky top-24 hidden max-h-[calc(100svh-8rem)] w-72 shrink-0 flex-col gap-4 overflow-y-auto lg:flex">
          <Card>
            <CardHeader>
              <CardTitle className="text-heading">Company data</CardTitle>
              <CardDescription>
                {sample.loaded
                  ? "The assistant can query sample records: people, leave, expenses and incidents."
                  : isAdmin
                    ? "Load sample records (people, leave, expenses, incidents) for the assistant to query."
                    : "No company records yet. An admin can load sample data."}
              </CardDescription>
            </CardHeader>
            {isAdmin && (
              <CardContent>
                <SampleDataButton loaded={sample.loaded} />
              </CardContent>
            )}
          </Card>
          <Card>
            <CardHeader>
              <CardTitle className="text-heading">Tickets</CardTitle>
              <CardDescription>
                Created by the assistant, with your approval.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {tickets.length === 0 ? (
                <p className="text-sm text-muted-foreground">None yet.</p>
              ) : (
                <ul className="flex flex-col gap-3" aria-label="Tickets">
                  {tickets.map((ticket) => (
                    <li
                      key={ticket.key}
                      className="flex flex-col gap-1 text-sm"
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="font-mono text-xs text-muted-foreground">
                          {ticket.key}
                        </span>
                        <Badge variant="outline">{ticket.priority}</Badge>
                      </span>
                      <span className="text-heading">{ticket.summary}</span>
                    </li>
                  ))}
                </ul>
              )}
            </CardContent>
          </Card>
        </aside>
      </div>
    </>
  )
}
