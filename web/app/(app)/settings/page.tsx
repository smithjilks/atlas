import type { Metadata } from "next"
import { redirect } from "next/navigation"

import { PageHeader } from "@/components/app/page-header"
import { ClearModelButton } from "@/components/ai/clear-model-button"
import { ModelSettingsForm } from "@/components/ai/model-settings-form"
import { ProviderLogo } from "@/components/ai/provider-logo"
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
import type { AiSettings } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Settings · Atlas" }

export default async function SettingsPage() {
  const session = await requireTenantSession("/settings")
  if (!can(session, "SETTINGS_MANAGE")) {
    redirect("/")
  }
  // 204 when the workspace hasn't chosen a model yet.
  const current =
    (await api<AiSettings | undefined>("/api/ai-settings")) ?? null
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
      </div>
    </>
  )
}
