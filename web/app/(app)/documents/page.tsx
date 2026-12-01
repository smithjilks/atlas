import type { Metadata } from "next"

import { PageHeader } from "@/components/app/page-header"
import { DocumentsTable } from "@/components/documents/documents-table"
import { RefreshWhileProcessing } from "@/components/documents/refresh-while-processing"
import { UploadDropzone } from "@/components/documents/upload-dropzone"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { api } from "@/lib/api/client"
import type { AtlasDocument } from "@/lib/api/types"
import { can, requireTenantSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Documents · Atlas" }

export default async function DocumentsPage() {
  const session = await requireTenantSession("/documents")
  const documents = await api<AtlasDocument[]>("/api/documents")
  const processing = documents.some(
    (document) => document.status === "UPLOADED"
  )
  return (
    <>
      <PageHeader title="Documents" />
      <RefreshWhileProcessing active={processing} />
      <div className="flex flex-col gap-4 p-4 md:p-6">
        <p className="text-muted-foreground">
          Files your team&apos;s answers come from, in {session.tenant.name}.
        </p>
        {can(session, "DOCUMENTS_WRITE") && (
          <Card>
            <CardHeader>
              <CardTitle className="text-lg text-heading">
                Upload documents
              </CardTitle>
              <CardDescription>
                Atlas reads each file and keeps its text ready for questions.
                Uploading the same file twice keeps one copy.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <UploadDropzone />
            </CardContent>
          </Card>
        )}
        <Card className="overflow-hidden p-0">
          <DocumentsTable documents={documents} />
        </Card>
      </div>
    </>
  )
}
