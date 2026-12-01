import { CircleCheck, CircleX, LoaderCircle } from "lucide-react"

import type { DocumentStatus as Status } from "@/lib/api/types"
import { cn } from "@/lib/utils"

const STATUS = {
  UPLOADED: {
    label: "Processing",
    icon: LoaderCircle,
    className: "text-warning",
  },
  PARSED: { label: "Ready", icon: CircleCheck, className: "text-success" },
  FAILED: { label: "Failed", icon: CircleX, className: "text-destructive" },
} as const

export function statusLabel(status: Status) {
  return STATUS[status].label
}

/** Icon and coloured label, like the status column of the Figma kit's order table. */
export function DocumentStatus({ status }: { status: Status }) {
  const { label, icon: Icon, className } = STATUS[status]
  return (
    <span
      className={cn("inline-flex items-center gap-1.5 font-medium", className)}
    >
      <Icon
        className={cn("size-4", status === "UPLOADED" && "animate-spin")}
        aria-hidden
      />
      {label}
    </span>
  )
}
