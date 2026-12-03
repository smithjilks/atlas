import { expect, test, type Page } from "@playwright/test"

/**
 * The demo: a member of the seeded Northwind Traders workspace looks at its documents, asks a
 * question and opens the cited source, then asks the assistant something that needs both the
 * documents and the company's data, and approves the ticket it proposes. The workspace's model is
 * whatever it is set to (the stand-in server keeps a recording free).
 */
const EMAIL = process.env.ATLAS_SEED_EMAIL ?? "seed@atlas.test"
const PASSWORD = process.env.ATLAS_SEED_PASSWORD ?? "seed documents password"
const WORKSPACE = "Northwind Traders"

const pause = (page: Page, ms = 1500) => page.waitForTimeout(ms)

async function type(page: Page, label: string, text: string) {
  const box = page.getByLabel(label)
  await box.click()
  await box.pressSequentially(text, { delay: 35 })
  await pause(page, 400)
  await page.keyboard.press("Enter")
}

test("demo", async ({ page }) => {
  await page.goto("/sign-in")
  await page.getByLabel("Email").pressSequentially(EMAIL, { delay: 25 })
  await page.getByLabel("Password").fill(PASSWORD)
  await page.getByRole("button", { name: "Sign in" }).click()

  const switcher = page.getByRole("button", { name: /Switch workspace/ })
  await expect(switcher).toBeVisible()
  if (!(await switcher.textContent())?.includes(WORKSPACE)) {
    await switcher.click()
    await page.getByRole("menuitem", { name: new RegExp(WORKSPACE) }).click()
  }
  await expect(page.getByText(`You're working in ${WORKSPACE}`)).toBeVisible()
  await pause(page)

  // The workspace's documents, parsed and indexed.
  await page.getByRole("link", { name: "Documents", exact: true }).click()
  await expect(page.getByText("Ready").first()).toBeVisible()
  await pause(page, 2500)

  // A question, answered with citations; the source opens beside the answer.
  await page.getByRole("link", { name: "Ask", exact: true }).click()
  await type(page, "Your question", "How many days of annual leave do I get?")
  const source = page.getByRole("button", { name: /^Source 1:/ }).first()
  await expect(source).toBeVisible({ timeout: 60_000 })
  await pause(page)
  await source.click()
  await pause(page, 3000)
  await page.keyboard.press("Escape")

  // The assistant: documents and company data in one answer, then a ticket that waits for approval.
  await page.getByRole("link", { name: "Assistant", exact: true }).click()
  const load = page.getByRole("button", { name: "Load sample data" })
  if (await load.isVisible()) {
    await load.click()
    await expect(page.getByText("Sample company data loaded.")).toBeVisible()
  }
  await type(page, "Your request", "Who has leave left over this year?")
  await expect(
    page
      .getByRole("list", { name: "Steps" })
      .getByText("Queried company data")
      .first()
  ).toBeVisible({ timeout: 60_000 })
  await pause(page, 3000)

  await type(page, "Your request", "Open a ticket to review leave carry-over")
  const approval = page.getByRole("region", { name: "Approval needed" })
  await expect(approval).toBeVisible({ timeout: 60_000 })
  await pause(page, 2500)
  await approval.getByRole("button", { name: "Approve" }).click()
  await expect(page.getByRole("list", { name: "Tickets" })).toBeVisible({
    timeout: 30_000,
  })
  await pause(page, 3000)
})
