import { expect, test } from "@playwright/test"

import { adminOf, invite, PASSWORD, signUp, uniqueEmail } from "./support/app"
import { invitationLink, newestEmailId } from "./support/mailpit"

test("an invitee signs up from the email, then the admin changes their role and removes them", async ({
  browser,
}) => {
  const { page: admin } = await adminOf(browser, "Acme Logistics")
  const email = uniqueEmail("invitee")
  await invite(admin, email, "Editor")
  await expect(
    admin.getByRole("cell", { name: email, exact: true })
  ).toBeVisible()

  const link = await invitationLink(email)
  const invitee = await (await browser.newContext()).newPage()
  await invitee.goto(link)
  await expect(
    invitee.getByRole("heading", { name: "Join Acme Logistics" })
  ).toBeVisible()
  await expect(invitee.getByLabel("Email")).toHaveValue(email)
  await invitee.getByLabel("Name").fill("Jordan Lee")
  await invitee.getByLabel("Password").fill(PASSWORD)
  await invitee
    .getByRole("button", { name: "Create account and join Acme Logistics" })
    .click()
  await expect(
    invitee.getByText("You're working in Acme Logistics")
  ).toBeVisible()
  await expect(
    invitee.getByRole("button", { name: /Current workspace/ })
  ).toContainText("Editor")
  await expect(
    invitee.getByRole("link", { name: "Invitations", exact: true })
  ).toHaveCount(0)

  await invitee.goto(link)
  await expect(invitee.getByText("This invitation has been used")).toBeVisible()

  await admin.goto("/members")
  await admin.getByRole("combobox", { name: "Role for Jordan Lee" }).click()
  await admin.getByRole("option", { name: /^Member/ }).click()
  await expect(admin.getByText("Jordan Lee is now a Member.")).toBeVisible()

  await admin.getByRole("button", { name: "Remove Jordan Lee" }).click()
  await admin.getByRole("button", { name: "Remove", exact: true }).click()
  await expect(admin.getByText("Jordan Lee was removed.")).toBeVisible()
  await expect(admin.getByText("Jordan Lee")).toHaveCount(0)

  // Their token was for the workspace they no longer belong to.
  await invitee.goto("/members")
  await expect(invitee).toHaveURL(/\/sign-in/)
})

test("someone with an account accepts while signed in", async ({ browser }) => {
  const { page: admin } = await adminOf(browser, "Globex")
  const email = uniqueEmail("existing")
  const existing = await (await browser.newContext()).newPage()
  await signUp(existing, "Sam Park", email)
  await expect(existing).toHaveURL(/\/onboarding$/)

  await invite(admin, email)
  const link = await invitationLink(email)

  // Opened by the wrong account, the page says so.
  await admin.goto(link)
  await expect(admin.getByText(/but you're signed in as/)).toBeVisible()

  await existing.goto(link)
  await existing.getByRole("button", { name: "Join Globex" }).click()
  await expect(existing.getByText("You're working in Globex")).toBeVisible()
})

test("the only admin can't step down", async ({ browser }) => {
  const { page: admin } = await adminOf(browser, "Initech")
  await admin.goto("/members")
  await admin.getByRole("combobox", { name: "Role for Amara Okafor" }).click()
  await admin.getByRole("option", { name: /^Editor/ }).click()
  await expect(admin.getByText(/at least one admin/)).toBeVisible()
})

test("resending replaces the link, and cancelling removes the invitation", async ({
  browser,
}) => {
  const { page: admin } = await adminOf(browser, "Umbrella")
  const email = uniqueEmail("pending")
  await invite(admin, email)
  const first = await invitationLink(email)

  await admin.getByLabel("Email address").fill(email)
  await admin
    .getByRole("button", { name: "Send invitation", exact: true })
    .click()
  await expect(
    admin.getByText("already has a pending invitation")
  ).toBeVisible()

  const firstId = await newestEmailId(email)
  await admin
    .getByRole("button", { name: `Resend invitation to ${email}` })
    .click()
  await expect(admin.getByText("The old one no longer works")).toBeVisible()
  const second = await invitationLink(email, { after: firstId })
  expect(second).not.toBe(first)

  const visitor = await (await browser.newContext()).newPage()
  await visitor.goto(first)
  await expect(
    visitor.getByText("This invitation link isn't valid")
  ).toBeVisible()
  await visitor.goto(second)
  await expect(
    visitor.getByRole("heading", { name: "Join Umbrella" })
  ).toBeVisible()

  await admin
    .getByRole("button", { name: `Cancel invitation to ${email}` })
    .click()
  await admin
    .getByRole("button", { name: "Cancel invitation", exact: true })
    .click()
  await expect(admin.getByText("No pending invitations.")).toBeVisible()
  await visitor.goto(second)
  await expect(
    visitor.getByText("This invitation link isn't valid")
  ).toBeVisible()
})

test("a member leaves and is signed out", async ({ browser }) => {
  const { page: admin } = await adminOf(browser, "Hooli")
  const email = uniqueEmail("leaver")
  await invite(admin, email)
  const member = await (await browser.newContext()).newPage()
  await member.goto(await invitationLink(email))
  await member.getByLabel("Name").fill("Riley Chen")
  await member.getByLabel("Password").fill(PASSWORD)
  await member.getByRole("button", { name: /Create account and join/ }).click()

  await member.getByRole("link", { name: "Members", exact: true }).click()
  await member.getByRole("button", { name: "Leave workspace" }).click()
  await member.getByRole("button", { name: "Leave", exact: true }).click()
  await expect(member).toHaveURL(/\/sign-in\?left=Hooli$/)
  await expect(member.getByText("You left Hooli.")).toBeVisible()
})
