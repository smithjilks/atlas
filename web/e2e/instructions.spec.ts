import { expect, test, type Page } from "@playwright/test"

import { chooseStandInModel, uploadPdf } from "./support/ai"
import { adminOf } from "./support/app"

/**
 * Workspace answer instructions end to end. The stand-in model follows an answer format of the
 * form 'Begin with "…"' (see support/ai.ts), so the page shows which version reached the model.
 */
test.describe("answer instructions", () => {
  test.setTimeout(180_000)

  test("an admin activates a format, answers follow it, and rolling back restores the earlier one", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Hooli Helpdesk")
    await chooseStandInModel(page)
    await uploadPdf(page, "working-hours.pdf", [
      "Working hours",
      "Core hours are 10:00 to 16:00 on weekdays.",
    ])

    await saveVersion(
      page,
      'Begin with "Short answer:"',
      "Short answers",
      "use"
    )
    await expect(page.getByText("Answers use version 1.")).toBeVisible()
    await expectAnswerToStartWith(page, "Short answer: According to")

    // A draft doesn't change answers until it's put into use.
    await saveVersion(page, 'Begin with "In brief:"', "Try in brief", "draft")
    const versions = page.getByRole("list", { name: "Versions" })
    await expect(
      versions.getByRole("listitem", { name: "Version 2" })
    ).toBeVisible()
    await expect(page.getByText("Answers use version 1.")).toBeVisible()
    await versions
      .getByRole("listitem", { name: "Version 2" })
      .getByRole("button", { name: "Use this version" })
      .click()
    await expect(page.getByText("Answers use version 2.")).toBeVisible()
    await expectAnswerToStartWith(page, "In brief: According to")

    // The change is visible line by line.
    await page.getByRole("link", { name: "Settings", exact: true }).click()
    await versions
      .getByRole("listitem", { name: "Version 2" })
      .getByRole("button", { name: "Compare" })
      .click()
    const compare = page.getByRole("dialog")
    await expect(
      compare.getByText('Removed: Begin with "Short answer:"')
    ).toBeVisible()
    await expect(
      compare.getByText('Added: Begin with "In brief:"')
    ).toBeVisible()
    await page.keyboard.press("Escape")

    // Rolling back is putting the earlier version back into use.
    await versions
      .getByRole("listitem", { name: "Version 1" })
      .getByRole("button", { name: "Use this version" })
      .click()
    await expect(page.getByText("Answers use version 1.")).toBeVisible()
    await page.getByText("Activity").click()
    const activity = page.getByRole("list", { name: "Activity" })
    await expect(activity.getByRole("listitem")).toHaveCount(3)
    await expect(activity.getByRole("listitem").first()).toContainText(
      "Version 1 put into use by Amara Okafor"
    )
    await expectAnswerToStartWith(page, "Short answer: According to")

    // Turned off, answers go back to Atlas's own format.
    await page.getByRole("link", { name: "Settings", exact: true }).click()
    await page.getByRole("button", { name: "Turn off" }).click()
    await expect(
      page.getByText("Answers use Atlas's own instructions only.")
    ).toBeVisible()
    await expectAnswerToStartWith(page, "According to the documents:")
  })
})

async function saveVersion(
  page: Page,
  format: string,
  note: string,
  intent: "use" | "draft"
) {
  await page.getByRole("link", { name: "Settings", exact: true }).click()
  await page
    .getByLabel("System prompt")
    .fill("You answer for the Hooli helpdesk.")
  await page.getByLabel("Answer format (optional)").fill(format)
  await page.getByLabel("What changed (optional)").fill(note)
  await page
    .getByRole("button", {
      name: intent === "use" ? "Save and use" : "Save as draft",
    })
    .click()
  await expect(page.getByText(/^Saved version \d+\./)).toBeVisible()
}

async function expectAnswerToStartWith(page: Page, start: string) {
  await page.getByRole("link", { name: "Ask", exact: true }).click()
  await page
    .getByLabel("Your question")
    .fill("What are the core working hours?")
  await page.keyboard.press("Enter")
  await expect(page.getByText(new RegExp(`^${start}`)).first()).toBeVisible({
    timeout: 30_000,
  })
}
