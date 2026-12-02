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

/** "840 KB", "12.4 MB" */
export function formatBytes(bytes: number) {
  if (bytes < 1024) {
    return `${bytes} B`
  }
  const units = ["KB", "MB", "GB"]
  let value = bytes / 1024
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit++
  }
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${units[unit]}`
}

/** "just now", "5 min ago", "3 hours ago", "yesterday", then "1 Dec 2026". */
export function formatRelative(iso: string, now = Date.now()) {
  const minutes = Math.floor((now - new Date(iso).getTime()) / 60_000)
  if (minutes < 1) {
    return "just now"
  }
  if (minutes < 60) {
    return `${minutes} min ago`
  }
  const hours = Math.floor(minutes / 60)
  if (hours < 24) {
    return hours === 1 ? "1 hour ago" : `${hours} hours ago`
  }
  return hours < 48 ? "yesterday" : formatDate(iso)
}
