import type { Metadata } from "next"
import Link from "next/link"

import { SignUpForm } from "@/components/auth/sign-up-form"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { safeReturnPath } from "@/lib/forms"

export const metadata: Metadata = { title: "Create an account · Atlas" }

export default async function SignUpPage({
  searchParams,
}: PageProps<"/sign-up">) {
  const { next } = await searchParams
  const returnTo = safeReturnPath(typeof next === "string" ? next : undefined)
  const signInHref =
    returnTo === "/"
      ? "/sign-in"
      : `/sign-in?next=${encodeURIComponent(returnTo)}`
  return (
    <Card>
      <CardHeader>
        <CardTitle
          role="heading"
          aria-level={1}
          className="text-2xl text-heading"
        >
          Create your account
        </CardTitle>
        <CardDescription>
          Get answers from your company&apos;s documents, with citations.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <SignUpForm next={returnTo} />
      </CardContent>
      <CardFooter className="justify-center text-sm text-muted-foreground">
        Already have an account?&nbsp;
        <Link
          href={signInHref}
          className="font-bold text-info underline-offset-4 hover:underline"
        >
          Sign in
        </Link>
      </CardFooter>
    </Card>
  )
}
