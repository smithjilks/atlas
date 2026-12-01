"use client"

import { Check, ChevronsUpDown, Plus } from "lucide-react"
import Link from "next/link"

import { switchTenant } from "@/app/(app)/actions"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
} from "@/components/ui/sidebar"
import type { TenantMembership } from "@/lib/api/types"

import { roleLabel } from "./roles"

/** The current tenant, and a menu to switch to another one or create a new one. */
export function TenantSwitcher({
  current,
  tenants,
}: {
  current: TenantMembership
  tenants: TenantMembership[]
}) {
  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              variant="outline"
              className="data-[state=open]:bg-sidebar-accent"
              aria-label={`Current workspace: ${current.name}. Switch workspace`}
            >
              <span
                aria-hidden
                className="flex size-8 shrink-0 items-center justify-center rounded-md bg-secondary font-bold text-secondary-foreground"
              >
                {initial(current.name)}
              </span>
              <span className="grid flex-1 text-left leading-tight">
                <span className="truncate font-bold text-heading">
                  {current.name}
                </span>
                <span className="truncate text-xs">
                  {roleLabel(current.role)}
                </span>
              </span>
              <ChevronsUpDown className="ml-auto" aria-hidden />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-60"
            align="start"
          >
            <DropdownMenuLabel className="text-xs text-muted-foreground">
              Workspaces
            </DropdownMenuLabel>
            {tenants.map((tenant) => (
              <form key={tenant.id} action={switchTenant}>
                <input type="hidden" name="tenantId" value={tenant.id} />
                <DropdownMenuItem asChild>
                  <button
                    type="submit"
                    className="w-full"
                    disabled={tenant.id === current.id}
                  >
                    <span
                      aria-hidden
                      className="flex size-6 items-center justify-center rounded-sm bg-secondary text-xs font-bold text-secondary-foreground"
                    >
                      {initial(tenant.name)}
                    </span>
                    <span className="flex-1 truncate text-left">
                      {tenant.name}
                    </span>
                    {tenant.id === current.id && <Check aria-label="Current" />}
                  </button>
                </DropdownMenuItem>
              </form>
            ))}
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild>
              <Link href="/onboarding">
                <Plus aria-hidden />
                Create a workspace
              </Link>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}

function initial(name: string) {
  return name.trim().charAt(0).toUpperCase() || "?"
}
