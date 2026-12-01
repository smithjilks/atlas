"use client"

import { useState } from "react"

import { ROLES, roleDescription, roleLabel } from "@/components/app/roles"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import type { Role } from "@/lib/api/types"

/** Picks a role; each option says what the role can do. */
export function RoleSelect({
  id,
  name,
  value,
  defaultValue,
  onValueChange,
  disabled,
  label,
  className,
}: {
  id?: string
  name?: string
  value?: Role
  defaultValue?: Role
  onValueChange?: (role: Role) => void
  disabled?: boolean
  /** Accessible name when there's no visible label. */
  label?: string
  className?: string
}) {
  // The trigger shows just the role's name; the options also say what each role can do.
  const [chosen, setChosen] = useState(defaultValue)
  const shown = value ?? chosen
  return (
    <Select
      name={name}
      value={value}
      defaultValue={defaultValue}
      onValueChange={(next) => {
        setChosen(next as Role)
        onValueChange?.(next as Role)
      }}
      disabled={disabled}
    >
      <SelectTrigger id={id} aria-label={label} className={className}>
        <SelectValue>{shown && roleLabel(shown)}</SelectValue>
      </SelectTrigger>
      <SelectContent>
        {ROLES.map((role) => (
          <SelectItem key={role} value={role} textValue={roleLabel(role)}>
            <span className="flex flex-col">
              <span className="font-bold">{roleLabel(role)}</span>
              <span className="text-xs text-muted-foreground">
                {roleDescription(role)}
              </span>
            </span>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
