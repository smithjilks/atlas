"use client"

import { CloudUpload, LoaderCircle } from "lucide-react"
import { useRef, useState } from "react"
import { toast } from "sonner"

import { uploadDocument } from "@/app/(app)/documents/actions"
import { cn } from "@/lib/utils"

const ACCEPT = ".pdf,.docx,.html,.htm"
const MAX_BYTES = 50 * 1024 * 1024

/**
 * The dashed drop area from the Figma kit's image upload: drop files on it, or click to browse.
 * Files go up one at a time; each one is reported in a toast.
 */
export function UploadDropzone() {
  const input = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  // Plain state rather than a transition, so progress shows while each file goes up.
  const [progress, setProgress] = useState<{
    name: string
    index: number
    total: number
  } | null>(null)
  const pending = progress !== null

  async function upload(files: FileList | null) {
    const chosen = Array.from(files ?? [])
    if (chosen.length === 0 || pending) {
      return
    }
    try {
      for (const [index, file] of chosen.entries()) {
        if (!/\.(pdf|docx|html?)$/i.test(file.name)) {
          toast.error(
            `${file.name}: Atlas reads PDF, Word (.docx) and HTML files.`
          )
          continue
        }
        if (file.size > MAX_BYTES) {
          toast.error(`${file.name} is over the 50 MB limit.`)
          continue
        }
        setProgress({ name: file.name, index: index + 1, total: chosen.length })
        const formData = new FormData()
        formData.append("file", file)
        const result = await uploadDocument(formData)
        if (!result.ok) {
          toast.error(`${file.name}: ${result.error}`)
        } else if (result.duplicate) {
          toast.info(`${result.filename} is already in this workspace.`)
        } else {
          toast.success(`${result.filename} uploaded. Atlas is reading it now.`)
        }
      }
    } finally {
      setProgress(null)
      if (input.current) {
        input.current.value = ""
      }
    }
  }

  return (
    <label
      onDragOver={(event) => {
        event.preventDefault()
        setDragging(true)
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        void upload(event.dataTransfer.files)
      }}
      aria-busy={pending}
      className={cn(
        "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed border-border px-4 py-8 text-center transition-colors hover:border-primary hover:bg-primary/5 has-[input:focus-visible]:border-primary has-[input:focus-visible]:ring-3 has-[input:focus-visible]:ring-ring/50",
        dragging && "border-primary bg-primary/5",
        pending && "pointer-events-none opacity-80"
      )}
    >
      <span className="flex size-11 items-center justify-center rounded-full bg-primary text-primary-foreground">
        {pending ? (
          <LoaderCircle className="size-5 animate-spin" aria-hidden />
        ) : (
          <CloudUpload className="size-5" aria-hidden />
        )}
      </span>
      <span className="max-w-full truncate font-bold text-heading">
        {progress
          ? progress.total > 1
            ? `Uploading ${progress.index} of ${progress.total}: ${progress.name}`
            : `Uploading ${progress.name}…`
          : "Drop files here or browse"}
      </span>
      <span className="text-sm text-muted-foreground">
        PDF, Word (.docx) or HTML, up to 50 MB each
      </span>
      <input
        ref={input}
        type="file"
        name="file"
        accept={ACCEPT}
        multiple
        disabled={pending}
        onChange={(event) => void upload(event.target.files)}
        className="sr-only"
      />
    </label>
  )
}
