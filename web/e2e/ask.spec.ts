import { expect, test } from "@playwright/test"

import { adminOf } from "./support/app"
import { pdf } from "./support/documents"

/**
 * Asking a question end to end: the web app, the gateway, the AI service (found through Consul),
 * Qdrant, and the workspace's own model. The model is the AI service's stand-in server
 * (ai-service/tests/fake_model.py), set up as the workspace's Ollama server; it answers with the
 * first excerpt it was given and cites it as [1].
 */
const FAKE_MODEL_URL =
  process.env.E2E_FAKE_MODEL_URL ?? "http://localhost:11435"

test.describe("ask", () => {
  // Parsing and indexing the document comes first; the worker can be slow to warm up.
  test.setTimeout(180_000)

  test("an admin sets up a model, and a question about an uploaded PDF gets a cited answer", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Pied Piper Ops")

    await page.getByRole("link", { name: "Ask", exact: true }).click()
    await expect(
      page.getByText("This workspace hasn't chosen an AI model yet.")
    ).toBeVisible()
    await page.getByRole("link", { name: "Open settings" }).click()

    await expect(page).toHaveURL(/\/settings$/)
    await page.getByRole("radio", { name: /DeepSeek/ }).check()
    await page.getByRole("button", { name: "Save model" }).click()
    await expect(page.getByText("Enter an API key for DeepSeek")).toBeVisible()

    await page.getByRole("radio", { name: /Ollama/ }).check()
    await page.getByLabel("Model", { exact: true }).fill("stand-in")
    await page.getByLabel("Ollama server address").fill(FAKE_MODEL_URL)
    await page.getByRole("button", { name: "Save model" }).click()
    await expect(
      page.getByText("Saved. Questions now go to stand-in.")
    ).toBeVisible()

    const code = `ZX-${Date.now()}`
    await page.getByRole("link", { name: "Documents", exact: true }).click()
    await page.getByLabel(/Drop files here/).setInputFiles({
      name: "door-codes.pdf",
      mimeType: "application/pdf",
      buffer: pdf([
        "Office access",
        `The door code for the server room is ${code}.`,
        "Change it every quarter.",
      ]),
    })
    await expect(
      page.getByRole("row", { name: /door-codes\.pdf/ }).getByText("Ready")
    ).toBeVisible({ timeout: 150_000 })

    await page.getByRole("link", { name: "Ask", exact: true }).click()
    await page
      .getByLabel("Your question")
      .fill("What is the door code for the server room?")
    await page.keyboard.press("Enter")

    const chip = page.getByRole("button", { name: "Source 1: door-codes.pdf" })
    await expect(chip).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText(code).first()).toBeVisible()
    await chip.click()
    await expect(page.getByRole("dialog").getByText(code)).toBeVisible()
  })
})
