import { cn } from "@/lib/utils"

/** The Atlas wordmark: Lato bold, wide tracking, Ocean Green (matches the emails). */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "text-2xl font-bold tracking-[0.2em] text-primary",
        className
      )}
    >
      ATLAS
    </span>
  )
}
