import { Avatar, AvatarFallback } from "@/components/ui/avatar"

/** Avatar initials, name and email, as in the Figma tables. */
export function Person({
  name,
  email,
  you,
}: {
  name: string
  email: string
  you?: boolean
}) {
  return (
    <div className="flex items-center gap-3">
      <Avatar className="size-9">
        <AvatarFallback className="bg-secondary font-bold text-secondary-foreground">
          {initials(name)}
        </AvatarFallback>
      </Avatar>
      <div className="min-w-0">
        <div className="truncate font-bold text-heading">
          {name}
          {you && (
            <span className="ml-2 text-xs font-normal text-muted-foreground">
              (you)
            </span>
          )}
        </div>
        <div className="truncate text-sm text-muted-foreground">{email}</div>
      </div>
    </div>
  )
}

export function initials(name: string) {
  return (
    name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join("") || "?"
  )
}
