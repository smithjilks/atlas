import type { Role } from "@/lib/api/types"

export const ROLES: Role[] = ["ADMIN", "EDITOR", "MEMBER"]

export function roleLabel(role: Role) {
  return { ADMIN: "Admin", EDITOR: "Editor", MEMBER: "Member" }[role]
}

/** What each role can do, as shown next to role pickers. Matches core's Role permissions. */
export function roleDescription(role: Role) {
  return {
    ADMIN: "Manage people and settings, upload documents and ask questions",
    EDITOR: "Upload and manage documents and ask questions",
    MEMBER: "Ask questions and read the team's documents",
  }[role]
}
