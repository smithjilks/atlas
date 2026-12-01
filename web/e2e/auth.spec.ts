import { expect, test } from "@playwright/test"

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

test("switching workspace changes what the app shows", async ({ page }) => {
  await signUp(page, "Sam Park", uniqueEmail("switch"))
  await createWorkspace(page, "Initech")
  await page.getByRole("button", { name: /Switch workspace/ }).click()
  await page.getByRole("menuitem", { name: "Create a workspace" }).click()
  await createWorkspace(page, "Umbrella")

  await page.getByRole("button", { name: /Switch workspace/ }).click()
  await page.getByRole("menuitem", { name: /Initech/ }).click()
  await expect(page.getByText("You're working in Initech")).toBeVisible()
})
