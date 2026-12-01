import type { Metadata } from "next"
import Link from "next/link"

import { SignInForm } from "@/components/auth/sign-in-form"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { safeReturnPath } from "@/lib/forms"

export const metadata: Metadata = { title: "Sign in · Atlas" }

export default async function SignInPage({
  searchParams,
}: PageProps<"/sign-in">) {
  const { next, ended, left } = await searchParams
  const returnTo = safeReturnPath(typeof next === "string" ? next : undefined)
  const signUpHref =
    returnTo === "/"
      ? "/sign-up"
      : `/sign-up?next=${encodeURIComponent(returnTo)}`
  return (
    <Card>
      <CardHeader>
        <CardTitle
          role="heading"
          aria-level={1}
          className="text-2xl text-heading"
        >
          Sign in
        </CardTitle>
        <CardDescription>
          {typeof left === "string"
            ? `You left ${left}. Sign in to continue in your other workspaces.`
            : ended
              ? "Your session has ended. Sign in again to continue."
              : "Welcome back. Sign in to ask your team’s documents."}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <SignInForm next={returnTo} />
      </CardContent>
      <CardFooter className="justify-center text-sm text-muted-foreground">
        New to Atlas?&nbsp;
        <Link
          href={signUpHref}
          className="font-bold text-info underline-offset-4 hover:underline"
        >
          Create an account
        </Link>
      </CardFooter>
    </Card>
  )
}
