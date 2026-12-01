import { expect, type Browser, type Page } from "@playwright/test"

export const PASSWORD = "correct horse battery"

let counter = 0

/** An address no other test or run has used. */
export function uniqueEmail(name: string) {
  return `${name}-${Date.now()}-${process.pid}-${counter++}@example.com`
}

export async function signUp(page: Page, name: string, email: string) {
  await page.goto("/sign-up")
  await page.getByLabel("Name").fill(name)
  await page.getByLabel("Work email").fill(email)
  await page.getByLabel("Password").fill(PASSWORD)
  await page.getByRole("button", { name: "Create account" }).click()
}

export async function createWorkspace(page: Page, name: string) {
  await expect(page).toHaveURL(/\/onboarding$/)
  await page.getByLabel("Workspace name").fill(name)
  await page.getByRole("button", { name: "Create workspace" }).click()
  await expect(page.getByText(`You're working in ${name}`)).toBeVisible()
}

/** A new browser session for someone with their own account and workspace. */
export async function adminOf(browser: Browser, workspace: string) {
  const page = await (await browser.newContext()).newPage()
  const email = uniqueEmail("admin")
  await signUp(page, "Amara Okafor", email)
  await createWorkspace(page, workspace)
  return { page, email }
}

export async function invite(
  page: Page,
  email: string,
  role?: "Admin" | "Editor" | "Member"
) {
  await page.goto("/invitations")
  await page.getByLabel("Email address").fill(email)
  if (role) {
    await page.getByRole("combobox").click()
    await page.getByRole("option", { name: new RegExp(`^${role}`) }).click()
  }
  await page
    .getByRole("button", { name: "Send invitation", exact: true })
    .click()
  await expect(page.getByText(`Invitation sent to ${email}.`)).toBeVisible()
}
