"use client"

import { DatabaseZap } from "lucide-react"
import { useTransition } from "react"
import { toast } from "sonner"

import { loadSampleData } from "@/app/(app)/assistant/actions"
import { Button } from "@/components/ui/button"

export function SampleDataButton({ loaded }: { loaded: boolean }) {
  const [pending, startTransition] = useTransition()
  return (
    <Button
      variant={loaded ? "outline" : "default"}
      size="sm"
      disabled={pending}
      onClick={() =>
        startTransition(async () => {
          const result = await loadSampleData()
          if (result.ok) {
            toast.success("Sample company data loaded.")
          } else {
            toast.error(result.error)
          }
        })
      }
    >
      <DatabaseZap aria-hidden />
      {loaded ? "Reload sample data" : "Load sample data"}
    </Button>
  )
}
