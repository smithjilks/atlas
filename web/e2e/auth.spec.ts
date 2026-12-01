import { expect, test, type BrowserContext } from "@playwright/test"

import { createWorkspace, PASSWORD, signUp, uniqueEmail } from "./support/app"

test("a new account creates its first workspace and lands in it", async ({
  page,
}) => {
  await signUp(page, "Amara Okafor", uniqueEmail("new"))
  await createWorkspace(page, "Acme Logistics")
  await expect(
    page.getByRole("heading", { name: "Welcome, Amara" })
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: /Current workspace: Acme Logistics/ })
  ).toBeVisible()
})

test("signed-out visitors are sent to sign in and brought back afterwards", async ({
  page,
}) => {
  const email = uniqueEmail("back")
  await signUp(page, "Jordan Lee", email)
  await createWorkspace(page, "Globex")
  await page.getByRole("button", { name: /Account:/ }).click()
  await page.getByRole("menuitem", { name: "Sign out" }).click()
  await expect(page).toHaveURL(/\/sign-in$/)

  await page.goto("/members")
  await expect(page).toHaveURL(/\/sign-in\?next=%2Fmembers$/)
  await page.getByLabel("Email").fill(email)
  await page.getByLabel("Password").fill("not the password")
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(
    page.getByText("That email and password don't match an account.")
  ).toBeVisible()

  await page.getByLabel("Password").fill(PASSWORD)
  await page.getByRole("button", { name: "Sign in" }).click()
  await expect(page).toHaveURL(/\/members$/)
  await expect(page.getByRole("heading", { name: "Members" })).toBeVisible()
})

test("switching workspace changes what the app shows", async ({
  page,
  context,
}) => {
  await signUp(page, "Sam Park", uniqueEmail("switch"))
  await createWorkspace(page, "Initech")
  await page.getByRole("button", { name: /Switch workspace/ }).click()
  await page.getByRole("menuitem", { name: "Create a workspace" }).click()
  await createWorkspace(page, "Umbrella")

  await page.getByRole("button", { name: /Switch workspace/ }).click()
  await page.getByRole("menuitem", { name: /Initech/ }).click()
  await expect(page.getByText("You're working in Initech")).toBeVisible()

  // Refreshed tokens stay in the workspace switched to.
  await context.clearCookies({ name: "atlas_session" })
  await page.reload()
  await expect(page.getByText("You're working in Initech")).toBeVisible()
})

test("an expired access token is refreshed without signing in again", async ({
  page,
  context,
}) => {
  await signUp(page, "Riley Chen", uniqueEmail("refresh"))
  await createWorkspace(page, "Stark Industries")
  const before = await refreshCookie(context)

  // The browser drops the access cookie when the token expires.
  await context.clearCookies({ name: "atlas_session" })
  await page.goto("/members")

  await expect(page).toHaveURL(/\/members$/)
  await expect(page.getByText("1 person in Stark Industries.")).toBeVisible()
  const cookies = await context.cookies()
  expect(
    cookies.find((cookie) => cookie.name === "atlas_session")
  ).toBeDefined()
  expect(await refreshCookie(context)).not.toBe(before)
})

test("signing out ends the sign-in, so its refresh token stops working", async ({
  page,
  context,
}) => {
  await signUp(page, "Morgan Diaz", uniqueEmail("revoked"))
  await createWorkspace(page, "Wayne Enterprises")
  const stolen = (await context.cookies()).find(
    (cookie) => cookie.name === "atlas_refresh"
  )!

  await page.getByRole("button", { name: /Account:/ }).click()
  await page.getByRole("menuitem", { name: "Sign out" }).click()
  await expect(page).toHaveURL(/\/sign-in$/)

  await context.addCookies([stolen])
  await page.goto("/members")
  await expect(page).toHaveURL(/\/sign-in\?next=%2Fmembers&ended=1$/)
  expect(
    (await context.cookies()).find((cookie) => cookie.name === "atlas_refresh")
  ).toBeUndefined()
})

async function refreshCookie(context: BrowserContext) {
  return (await context.cookies()).find(
    (cookie) => cookie.name === "atlas_refresh"
  )?.value
}
