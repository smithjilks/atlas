import { AppSidebar } from "@/components/app/app-sidebar"
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar"
import { Toaster } from "@/components/ui/sonner"
import { requireTenantSession } from "@/lib/auth/session"

/** The signed-in app: sidebar plus page. Users without a workspace are sent to create one. */
export default async function AppLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const { user, tenant, tenants } = await requireTenantSession()
  return (
    <SidebarProvider>
      <AppSidebar session={{ user, tenant, tenants }} />
      <SidebarInset className="bg-muted">{children}</SidebarInset>
      <Toaster position="top-right" />
    </SidebarProvider>
  )
}
