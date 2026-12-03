import { expect, test, type Page } from "@playwright/test"

import { chooseStandInModel, uploadPdf } from "./support/ai"
import { adminOf } from "./support/app"

/**
 * The assistant end to end: it searches the workspace's documents and queries its sample company
 * data in one run, and creates a Jira ticket only once the member approves. The model is the
 * stand-in server's scripted assistant (see support/ai.ts): for a question it searches the
 * documents and runs one SQL query; asked for a ticket, it creates one.
 */
test.describe("assistant", () => {
  test.setTimeout(180_000)

  test("answers from documents and data together, and creates a ticket only after approval", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Hooli Ops")
    await chooseStandInModel(page)
    await uploadPdf(page, "leave-policy.pdf", [
      "Annual leave",
      "Up to five unused days of leave carry over to the next year.",
    ])

    await page.getByRole("link", { name: "Assistant", exact: true }).click()
    await page.getByRole("button", { name: "Load sample data" }).click()
    await expect(page.getByText("Sample company data loaded.")).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Reload sample data" })
    ).toBeVisible()

    await send(page, "Who has leave left over this year?")
    const steps = page.getByRole("list", { name: "Steps" })
    await expect(steps.getByText("Searched the documents")).toBeVisible({
      timeout: 30_000,
    })
    await expect(steps.getByText("Queried company data")).toBeVisible()
    await expect(steps.getByText("12 rows")).toBeVisible()
    await expect(
      page.getByText(/Up to five unused days of leave carry over/).first()
    ).toBeVisible()
    await expect(page.getByText(/The data shows: Amara Okafor/)).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Source 1: leave-policy.pdf" })
    ).toBeVisible()

    // Asked for a ticket, it waits; declined, nothing is created.
    await send(page, "Open a ticket to review leave carry-over")
    const approval = page.getByRole("region", { name: "Approval needed" })
    await expect(approval).toBeVisible({ timeout: 30_000 })
    // The ticket as it would be created: the stand-in uses the request as summary and description.
    await expect(
      approval.getByText("Open a ticket to review leave carry-over").first()
    ).toBeVisible()
    await expect(approval.getByText("High")).toBeVisible()
    await expect(page.getByLabel("Your request")).toBeDisabled()
    await approval.getByRole("button", { name: "Decline" }).click()
    await expect(page.getByText("I didn't create the ticket.")).toBeVisible()
    await expect(page.getByRole("list", { name: "Tickets" })).toHaveCount(0)

    // Approved, it's created and listed.
    await send(page, "Open a ticket to review leave carry-over")
    await page
      .getByRole("region", { name: "Approval needed" })
      .getByRole("button", { name: "Approve and create" })
      .click()
    await expect(page.getByText(/Done: Created OPS-\d+/)).toBeVisible()
    await expect(
      page
        .getByRole("list", { name: "Tickets" })
        .getByText("Open a ticket to review leave carry-over")
    ).toBeVisible()
  })
})

async function send(page: Page, request: string) {
  await page.getByLabel("Your request").fill(request)
  await page.keyboard.press("Enter")
}
