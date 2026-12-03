import type { Metadata } from "next"
import Link from "next/link"
import { redirect } from "next/navigation"

import { PageHeader } from "@/components/app/page-header"
import { ClearModelButton } from "@/components/ai/clear-model-button"
import { FallbackForm } from "@/components/ai/fallback-form"
import { FastModelForm } from "@/components/ai/fast-model-form"
import { GuardEventsTable } from "@/components/ai/guard-events-table"
import { InstructionsForm } from "@/components/ai/instructions-form"
import { InstructionsHistoryList } from "@/components/ai/instructions-history"
import { ModelSettingsForm } from "@/components/ai/model-settings-form"
import { ProviderLogo } from "@/components/ai/provider-logo"
import { SearchKeyForm } from "@/components/ai/search-key-form"
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { providerInfo } from "@/lib/ai/providers"
import { api } from "@/lib/api/client"
import type {
  AiSettings,
  GuardEvent,
  InstructionsHistory,
} from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Settings · Atlas" }

export default async function SettingsPage() {
  const session = await requireTenantSession("/settings")
  if (!can(session, "SETTINGS_MANAGE")) {
    redirect("/")
  }
  // 204 when the workspace hasn't chosen a model yet.
  const [settings, guardEvents, instructions] = await Promise.all([
    api<AiSettings | undefined>("/api/ai-settings"),
    api<GuardEvent[]>("/api/guard-events"),
    api<InstructionsHistory>("/api/answer-instructions"),
  ])
  const current = settings ?? null
  const startFrom =
    instructions.versions.find((v) => v.id === instructions.activeId) ??
    instructions.versions[0] ??
    null
  return (
    <>
      <PageHeader title="Settings" />
      <div className="flex flex-col gap-4 p-4 md:p-6">
        <p className="text-muted-foreground">
          How {session.tenant.name} answers questions. Only admins see this
          page.
        </p>
        <Card>
          <CardHeader>
            <CardTitle className="text-lg text-heading">AI model</CardTitle>
            <CardDescription>
              {current ? (
                <span className="inline-flex items-center gap-2">
                  <ProviderLogo
                    provider={current.provider}
                    className="size-4"
                  />
                  Questions go to {current.model} on{" "}
                  {providerInfo(current.provider).name}
                  {current.apiKeyHint &&
                    `, key ending in ${current.apiKeyHint}`}
                  .
                </span>
              ) : (
                "No model yet: members can't ask questions until you choose one. Your workspace brings its own provider account; Atlas doesn't supply one."
              )}
            </CardDescription>
            {current && (
              <CardAction>
                <ClearModelButton />
              </CardAction>
            )}
          </CardHeader>
          <CardContent>
            <ModelSettingsForm current={current} />
          </CardContent>
        </Card>
        {current && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg text-heading">
                Cost and reliability
              </CardTitle>
              <CardDescription>
                Optional. A fast model answers simple lookups (&ldquo;What are
                core hours?&rdquo;) for less; questions that need reasoning
                still go to {current.model}. A fallback provider answers when{" "}
                {providerInfo(current.provider).name} is down or rate limiting
                your key. See what answers cost on the{" "}
                <Link href="/usage" className="underline underline-offset-4">
                  Usage
                </Link>{" "}
                page.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-8">
              <FastModelForm current={current} />
              <div className="flex flex-col gap-2">
                <h3 className="font-bold text-heading">Fallback provider</h3>
                <p className="text-sm text-muted-foreground">
                  {current.fallbackProvider
                    ? `If ${current.model} is unavailable, ${current.fallbackModel} on ${providerInfo(current.fallbackProvider).name} answers instead.`
                    : "None: when the main model is unavailable, members see an error."}{" "}
                  A rejected key or unknown model never falls back; fix those
                  above.
                </p>
                <FallbackForm current={current} />
              </div>
            </CardContent>
          </Card>
        )}
        {current && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg text-heading">Web search</CardTitle>
              <CardDescription>
                {current.hasSearchKey
                  ? `The assistant searches the web with your Tavily key, ending in ${current.searchKeyHint}.`
                  : "Give the assistant web search with your workspace's Tavily key. Without one, it uses your Atlas server's key if it has one, and otherwise doesn't search the web."}
              </CardDescription>
            </CardHeader>
            <CardContent>
              <SearchKeyForm hint={current.searchKeyHint} />
            </CardContent>
          </Card>
        )}
        <Card>
          <CardHeader>
            <CardTitle className="text-lg text-heading">
              Answer instructions
            </CardTitle>
            <CardDescription>
              Optional. Tell Atlas how to answer in this workspace: who it
              speaks for, its tone, and how answers are laid out. Each save is a
              new version; you choose which one answers use, and can go back to
              an earlier one at any time.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-6">
            <InstructionsForm start={startFrom} />
            {instructions.versions.length > 0 && (
              <InstructionsHistoryList history={instructions} />
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="text-lg text-heading">
              Blocked requests
            </CardTitle>
            <CardDescription>
              Questions Atlas refused as attempts to change how it works, and
              document excerpts or web results it kept from the model because
              they carried instructions. The latest 100.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <GuardEventsTable events={guardEvents} />
          </CardContent>
        </Card>
      </div>
    </>
  )
}
