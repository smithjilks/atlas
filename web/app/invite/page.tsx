import { CircleAlert, Clock, MailCheck } from "lucide-react"
import type { Metadata } from "next"
import Link from "next/link"

import { signOut } from "@/app/(auth)/actions"
import { roleDescription, roleLabel } from "@/components/app/roles"
import { SubmitButton } from "@/components/auth/submit-button"
import { AcceptForm } from "@/components/invite/accept-form"
import { InviteSignUpForm } from "@/components/invite/invite-sign-up-form"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Wordmark } from "@/components/wordmark"
import { api } from "@/lib/api/client"
import { ApiError } from "@/lib/api/errors"
import type { InvitationPreview } from "@/lib/api/types"
import { getSession } from "@/lib/auth/session"

export const metadata: Metadata = { title: "Invitation · Atlas" }

/** Where invite emails link to: shows the invitation, then accept, sign up or sign in. */
export default async function InvitePage({
  searchParams,
}: PageProps<"/invite">) {
  const { token } = await searchParams
  const preview =
    typeof token === "string" && token ? await lookup(token) : null
  return (
    <div className="flex min-h-svh flex-col bg-muted px-4 py-8">
      <Link href="/" className="self-start" aria-label="Atlas home">
        <Wordmark />
      </Link>
      <main className="flex flex-1 items-center justify-center py-8">
        <div className="w-full max-w-md">
          {preview && typeof token === "string" ? (
            <Invitation token={token} preview={preview} />
          ) : (
            <Notice
              icon={<CircleAlert className="text-destructive" aria-hidden />}
              title="This invitation link isn't valid"
              description="Check that you copied the whole link from the email, or ask for a new invitation."
            />
          )}
        </div>
      </main>
    </div>
  )
}

async function lookup(token: string) {
  try {
    return await api<InvitationPreview>("/api/invitations/lookup", {
      method: "POST",
      body: { token },
      anonymous: true,
    })
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null
    }
    throw error
  }
}

async function Invitation({
  token,
  preview,
}: {
  token: string
  preview: InvitationPreview
}) {
  if (preview.status === "EXPIRED") {
    return (
      <Notice
        icon={<Clock className="text-warning" aria-hidden />}
        title="This invitation has expired"
        description={`Invitations last 7 days. Ask an admin of ${preview.tenantName} to send you a new one.`}
      />
    )
  }
  if (preview.status === "ACCEPTED") {
    return (
      <Notice
        icon={<MailCheck className="text-primary" aria-hidden />}
        title="This invitation has been used"
        description={`If you joined ${preview.tenantName}, sign in to get started.`}
        action={
          <Button asChild className="w-full">
            <Link href="/sign-in">Sign in</Link>
          </Button>
        }
      />
    )
  }

  const session = await getSession()
  const invitePath = `/invite?token=${encodeURIComponent(token)}`
  const header = (
    <CardHeader>
      <CardTitle
        role="heading"
        aria-level={1}
        className="text-2xl text-heading"
      >
        Join {preview.tenantName}
      </CardTitle>
      <CardDescription>
        You&apos;ve been invited to {preview.tenantName} on Atlas as{" "}
        <Badge variant="secondary" className="align-middle">
          {roleLabel(preview.role)}
        </Badge>
        . You&apos;ll be able to {roleDescription(preview.role).toLowerCase()}.
      </CardDescription>
    </CardHeader>
  )

  if (session && session.user.email === preview.email) {
    return (
      <Card>
        {header}
        <CardContent>
          <AcceptForm token={token} workspace={preview.tenantName} />
        </CardContent>
      </Card>
    )
  }

  if (session) {
    return (
      <Card>
        {header}
        <CardContent className="flex flex-col gap-4">
          <p className="text-sm">
            This invitation is for <strong>{preview.email}</strong>, but
            you&apos;re signed in as <strong>{session.user.email}</strong>.
          </p>
          <form action={signOut}>
            <input type="hidden" name="next" value={invitePath} />
            <SubmitButton variant="outline" className="w-full">
              Sign out and continue as {preview.email}
            </SubmitButton>
          </form>
        </CardContent>
      </Card>
    )
  }

  return (
    <Card>
      {header}
      <CardContent>
        <InviteSignUpForm
          token={token}
          email={preview.email}
          workspace={preview.tenantName}
        />
      </CardContent>
      <CardFooter className="justify-center text-sm text-muted-foreground">
        Already have an account?&nbsp;
        <Link
          href={`/sign-in?next=${encodeURIComponent(invitePath)}`}
          className="font-bold text-info underline-offset-4 hover:underline"
        >
          Sign in to accept
        </Link>
      </CardFooter>
    </Card>
  )
}

function Notice({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode
  title: string
  description: string
  action?: React.ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <div className="[&_svg]:size-8">{icon}</div>
        <CardTitle
          role="heading"
          aria-level={1}
          className="text-xl text-heading"
        >
          {title}
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      {action && <CardContent>{action}</CardContent>}
    </Card>
  )
}
