"use client"

import { useRouter } from "next/navigation"
import { useEffect } from "react"

/** Re-renders the page every few seconds while any document is still being processed. */
export function RefreshWhileProcessing({
  active,
  intervalMs = 3000,
}: {
  active: boolean
  intervalMs?: number
}) {
  const router = useRouter()
  useEffect(() => {
    if (!active) {
      return
    }
    const timer = setInterval(() => router.refresh(), intervalMs)
    return () => clearInterval(timer)
  }, [active, intervalMs, router])
  return null
}
