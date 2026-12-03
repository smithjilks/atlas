import type { Metadata } from "next"
import Link from "next/link"
import { redirect } from "next/navigation"

import { PageHeader } from "@/components/app/page-header"
import { UsageTables } from "@/components/ai/usage-tables"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { api } from "@/lib/api/client"
import type { UsageSummary } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"
import { formatCost, formatCount } from "@/lib/usage"

export const metadata: Metadata = { title: "Usage · Atlas" }

const RANGES = [7, 30, 90]

export default async function UsagePage({
  searchParams,
}: {
  searchParams: Promise<{ days?: string }>
}) {
  const session = await requireTenantSession("/usage")
  if (!can(session, "SETTINGS_MANAGE")) {
    redirect("/")
  }
  const requested = Number((await searchParams).days)
  const days = RANGES.includes(requested) ? requested : 30
  const usage = await api<UsageSummary>(`/api/usage?days=${days}`)

  const answers = usage.perDay.reduce((sum, d) => sum + d.answers, 0)
  const cached = usage.perDay.reduce((sum, d) => sum + d.cached, 0)
  const priced = usage.perModel.filter((m) => m.costUsd !== null)
  const cost = priced.reduce((sum, m) => sum + (m.costUsd ?? 0), 0)
  const pricedAnswers = priced.reduce((sum, m) => sum + m.answers, 0)
  const unpriced = usage.perModel.some(
    (m) => m.costUsd === null && m.route !== "cache"
  )

  const tiles = [
    { label: "Answers", value: formatCount(answers) },
    {
      label: "Estimated cost",
      value: priced.length ? formatCost(cost) : "—",
      note: unpriced ? "Some models have no known price" : undefined,
    },
    {
      label: "Cost per answer",
      value: pricedAnswers ? formatCost(cost / pricedAnswers) : "—",
    },
    {
      label: "From the cache",
      value: answers ? `${Math.round((cached / answers) * 100)}%` : "—",
      note: `${formatCount(cached)} ${cached === 1 ? "answer" : "answers"} with no model call`,
    },
    {
      label: "Time to answer",
      value:
        usage.latency.p50Ms === null
          ? "—"
          : `${(usage.latency.p50Ms / 1000).toFixed(1)} s`,
      note:
        usage.latency.p95Ms === null
          ? undefined
          : `Median; 95% within ${(usage.latency.p95Ms / 1000).toFixed(1)} s`,
    },
  ]

  return (
    <>
      <PageHeader title="Usage" />
      <div className="flex flex-col gap-4 p-4 md:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-muted-foreground">
            What answers in {session.tenant.name} cost, estimated from the
            tokens each one used and your providers&apos; list prices.
          </p>
          <nav aria-label="Period" className="flex gap-1">
            {RANGES.map((range) => (
              <Button
                key={range}
                asChild
                size="sm"
                variant={range === days ? "default" : "outline"}
              >
                <Link
                  href={`/usage?days=${range}`}
                  aria-current={range === days ? "page" : undefined}
                >
                  {range} days
                </Link>
              </Button>
            ))}
          </nav>
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {tiles.map((tile) => (
            <Card key={tile.label} className="gap-1 py-4">
              <CardHeader className="px-4">
                <CardDescription>{tile.label}</CardDescription>
                <CardTitle className="text-2xl text-heading tabular-nums">
                  {tile.value}
                </CardTitle>
              </CardHeader>
              {tile.note && (
                <CardContent className="px-4 text-xs text-muted-foreground">
                  {tile.note}
                </CardContent>
              )}
            </Card>
          ))}
        </div>
        <UsageTables usage={usage} />
      </div>
    </>
  )
}
