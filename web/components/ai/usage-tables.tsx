import { Badge } from "@/components/ui/badge"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { providerInfo } from "@/lib/ai/providers"
import type { UsageSummary } from "@/lib/api/types"
import { formatDate } from "@/lib/format"
import { formatCost, formatCount, ROUTE_LABELS } from "@/lib/usage"

/** Usage by model (which route answered) and by day. */
export function UsageTables({ usage }: { usage: UsageSummary }) {
  if (usage.perDay.length === 0) {
    return (
      <Card>
        <CardContent className="text-sm text-muted-foreground">
          No questions answered in the last {usage.days} days.
        </CardContent>
      </Card>
    )
  }
  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-lg text-heading">By model</CardTitle>
          <CardDescription>
            Which model answered: the main one, the fast one for simple
            questions, the fallback when the main one was unavailable, or the
            cache for a question asked before.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Model</TableHead>
                <TableHead className="text-right">Answers</TableHead>
                <TableHead className="text-right">Tokens in / out</TableHead>
                <TableHead className="text-right">Cost</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {usage.perModel.map((row) => (
                <TableRow key={`${row.route}-${row.provider}-${row.model}`}>
                  <TableCell>
                    <div className="flex flex-col gap-1">
                      <span>
                        {row.route === "cache"
                          ? "Earlier answers"
                          : `${row.model} · ${row.provider ? providerInfo(row.provider).name : ""}`}
                      </span>
                      <Badge
                        variant={
                          row.route === "fallback" ? "destructive" : "secondary"
                        }
                      >
                        {ROUTE_LABELS[row.route]}
                      </Badge>
                    </div>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatCount(row.answers)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatCount(row.inputTokens)} /{" "}
                    {formatCount(row.outputTokens)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {row.costUsd === null ? "—" : formatCost(row.costUsd)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle className="text-lg text-heading">By day</CardTitle>
          <CardDescription>Newest first.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Day</TableHead>
                <TableHead className="text-right">Answers</TableHead>
                <TableHead className="text-right">Cached</TableHead>
                <TableHead className="text-right">Cost</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...usage.perDay].reverse().map((day) => (
                <TableRow key={day.day}>
                  <TableCell>{formatDate(day.day)}</TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatCount(day.answers)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatCount(day.cached)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {day.costUsd === null ? "—" : formatCost(day.costUsd)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}
