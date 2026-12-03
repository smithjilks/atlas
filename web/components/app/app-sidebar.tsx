"use client"

import {
  ChartColumn,
  FileText,
  House,
  Mail,
  MessageSquareText,
  Settings,
  Sparkles,
  Users,
  type LucideIcon,
} from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"

import { Wordmark } from "@/components/wordmark"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import type { Session, TenantMembership } from "@/lib/api/types"

import { TenantSwitcher } from "./tenant-switcher"
import { UserMenu } from "./user-menu"

type NavItem = { href: string; label: string; icon: LucideIcon }

/** The app's sidebar, laid out like the Figma kit: wordmark, workspace, grouped nav, account. */
export function AppSidebar({
  session,
}: {
  session: Pick<Session, "user" | "tenants"> & { tenant: TenantMembership }
}) {
  const pathname = usePathname()
  const canManageMembers = session.tenant.permissions.includes("MEMBERS_MANAGE")
  const canManageSettings =
    session.tenant.permissions.includes("SETTINGS_MANAGE")

  const main: NavItem[] = [
    { href: "/", label: "Home", icon: House },
    { href: "/ask", label: "Ask", icon: MessageSquareText },
    { href: "/assistant", label: "Assistant", icon: Sparkles },
    { href: "/documents", label: "Documents", icon: FileText },
  ]
  const team: NavItem[] = [
    { href: "/members", label: "Members", icon: Users },
    ...(canManageMembers
      ? [{ href: "/invitations", label: "Invitations", icon: Mail }]
      : []),
    ...(canManageSettings
      ? [
          { href: "/usage", label: "Usage", icon: ChartColumn },
          { href: "/settings", label: "Settings", icon: Settings },
        ]
      : []),
  ]

  return (
    <Sidebar>
      <SidebarHeader className="gap-4 px-4 pt-5">
        <Link href="/" aria-label="Atlas home" className="px-1">
          <Wordmark className="text-xl" />
        </Link>
        <TenantSwitcher current={session.tenant} tenants={session.tenants} />
      </SidebarHeader>
      <SidebarContent className="px-2">
        <NavGroup label="Main menu" items={main} pathname={pathname} />
        <NavGroup label="Team" items={team} pathname={pathname} />
      </SidebarContent>
      <SidebarFooter className="p-3">
        <UserMenu user={session.user} />
      </SidebarFooter>
    </Sidebar>
  )
}

function NavGroup({
  label,
  items,
  pathname,
}: {
  label: string
  items: NavItem[]
  pathname: string
}) {
  return (
    <SidebarGroup>
      <SidebarGroupLabel className="text-sm">{label}</SidebarGroupLabel>
      <SidebarGroupContent>
        <SidebarMenu className="gap-1">
          {items.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href)
            return (
              <SidebarMenuItem key={item.href}>
                <SidebarMenuButton
                  asChild
                  isActive={active}
                  className="h-10 text-base data-[active=true]:bg-sidebar-primary data-[active=true]:font-bold data-[active=true]:text-sidebar-primary-foreground [&_svg]:size-5"
                >
                  <Link
                    href={item.href}
                    aria-current={active ? "page" : undefined}
                  >
                    <item.icon aria-hidden />
                    <span>{item.label}</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
