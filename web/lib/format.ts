const date = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
})

/** "1 Dec 2026" */
export function formatDate(iso: string) {
  return date.format(new Date(iso))
}

/** "in 6 days", "in 3 hours", or "expired". */
export function timeUntil(iso: string, now = Date.now()) {
  const ms = new Date(iso).getTime() - now
  if (ms <= 0) {
    return "expired"
  }
  const hours = Math.round(ms / 3_600_000)
  if (hours < 24) {
    return hours <= 1 ? "in under an hour" : `in ${hours} hours`
  }
  const days = Math.round(hours / 24)
  return days === 1 ? "in 1 day" : `in ${days} days`
}
