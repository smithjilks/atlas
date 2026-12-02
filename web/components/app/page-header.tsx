import { SidebarTrigger } from "@/components/ui/sidebar"

/** The bar at the top of each page: page title (as in the Figma kit) and the mobile menu button. */
export function PageHeader({
  title,
  children,
}: {
  title: string
  children?: React.ReactNode
}) {
  return (
    <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-sidebar-border bg-background px-4 md:h-20 md:px-6">
      <SidebarTrigger className="md:hidden" aria-label="Open menu" />
      <h1 className="min-w-0 truncate text-xl font-bold text-brand md:text-2xl">
        {title}
      </h1>
      {children && (
        <div className="ml-auto flex items-center gap-2">{children}</div>
      )}
    </header>
  )
}
