import { expect, test, type Page } from "@playwright/test"

import { chooseStandInModel, FAKE_MODEL_URL, uploadPdf } from "./support/ai"
import { adminOf } from "./support/app"

/**
 * The fast model, the fallback provider and the answer cache, seen from the Usage page: a simple
 * question goes to the fast model, the same question again comes from the cache.
 */
test.describe("cost and latency", () => {
  test.setTimeout(180_000)

  test("simple questions use the fast model, repeats come from the cache, and admins see both", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Initech Costs")
    await chooseStandInModel(page)
    await uploadPdf(page, "working-hours.pdf", [
      "Working hours",
      "Core hours are 10:00 to 16:00 on weekdays.",
    ])

    await page.getByRole("link", { name: "Settings", exact: true }).click()
    await page.getByLabel("Fast model").fill("stand-in-fast")
    await page.getByRole("button", { name: "Save fast model" }).click()
    await expect(
      page.getByText("Saved. Simple questions now go to stand-in-fast.")
    ).toBeVisible()

    await page.getByLabel("Fallback provider").click()
    await page.getByRole("option", { name: "Ollama" }).click()
    await page.getByLabel("Fallback model").fill("stand-in-backup")
    await page.getByLabel("Fallback Ollama server address").fill(FAKE_MODEL_URL)
    await page.getByRole("button", { name: "Add fallback" }).click()
    await expect(
      page.getByText(
        "Saved. If stand-in is unavailable, stand-in-backup answers instead."
      )
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Remove fallback" })
    ).toBeVisible()

    await ask(page, "What are the core working hours?")
    await ask(page, "What are the core working hours?")

    await page.getByRole("link", { name: "Usage", exact: true }).click()
    await expect(page.getByRole("heading", { name: "Usage" })).toBeVisible()
    const byModel = page.getByRole("table").first()
    await expect(byModel.getByText("Fast model")).toBeVisible()
    await expect(byModel.getByText("Cache")).toBeVisible()
    await expect(byModel.getByText("Earlier answers")).toBeVisible()
    await expect(page.getByText("1 answer with no model call")).toBeVisible()
  })
})

async function ask(page: Page, question: string) {
  // A fresh page each time, so the previous answer's citations can't satisfy the wait below.
  await page.goto("/ask")
  await expect(page.getByRole("button", { name: /^Source 1:/ })).toHaveCount(0)
  await page.getByLabel("Your question").fill(question)
  await page.keyboard.press("Enter")
  // Finished (and recorded) once the citations arrive.
  await expect(
    page.getByRole("button", { name: "Source 1: working-hours.pdf" })
  ).toBeVisible({ timeout: 30_000 })
}
