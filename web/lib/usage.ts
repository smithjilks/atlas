import type { UsageRoute } from "@/lib/api/types"

const usd = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  maximumSignificantDigits: 3,
})
const count = new Intl.NumberFormat("en-GB")

/** "$0.0042", "$12.30": small amounts keep enough digits to compare. */
export function formatCost(value: number) {
  return value === 0 ? "$0" : usd.format(value)
}

export function formatCount(value: number) {
  return count.format(value)
}

export const ROUTE_LABELS: Record<UsageRoute, string> = {
  main: "Main model",
  fast: "Fast model",
  fallback: "Fallback",
  cache: "Cache",
}
