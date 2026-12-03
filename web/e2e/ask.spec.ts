import { expect, test, type Page } from "@playwright/test"

import { adminOf } from "./support/app"
import { pdf } from "./support/documents"

/**
 * Asking questions end to end: the web app, the gateway, the AI service (found through Consul),
 * Qdrant, core's conversation history and the workspace's own model. The model is the AI service's
 * stand-in server (ai-service/tests/fake_model.py), set up as the workspace's Ollama server; it
 * streams an answer from the first excerpt it was given, citing it as [1].
 */
const FAKE_MODEL_URL =
  process.env.E2E_FAKE_MODEL_URL ?? "http://localhost:11435"

test.describe("ask", () => {
  // Parsing and indexing the document comes first; the worker can be slow to warm up.
  test.setTimeout(180_000)

  test("an admin sets up a model, asks about an uploaded PDF and a follow-up, and a refresh keeps the conversation", async ({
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

    const code = await setUpModelAndDocument(page)

    await page.getByRole("link", { name: "Ask", exact: true }).click()
    // Hold back the page's refresh after the answer is saved until a source is open, so it always
    // lands while one is.
    let sourceOpened: () => void = () => {}
    const opened = new Promise<void>((resolve) => (sourceOpened = resolve))
    await page.route("**/ask?c=*", async (route) => {
      if (route.request().headers()["rsc"]) {
        await opened
      }
      await route.continue()
    })
    await ask(page, "What is the door code for the server room?")
    const firstChip = page.getByRole("button", {
      name: "Source 1: door-codes.pdf",
    })
    await expect(firstChip).toBeVisible({ timeout: 30_000 })
    await expect(page.getByText(code).first()).toBeVisible()
    await firstChip.click()
    const source = page.getByRole("dialog").getByText(code)
    await expect(source).toBeVisible()
    sourceOpened()
    // Once saved, the conversation gets an address (so a refresh reopens it) and joins the list,
    // and the source opened meanwhile stays open.
    await expect(page).toHaveURL(/\/ask\?c=[0-9a-f-]{36}$/)
    await expect(
      page
        .getByRole("navigation", { name: "Conversations" })
        .getByRole("link", {
          name: "What is the door code for the server room?",
        })
    ).toBeVisible()
    await expect(source).toBeVisible()
    await page.keyboard.press("Escape")

    await ask(page, "How often does it change?")
    await expect(
      page.getByRole("button", { name: "Source 1: door-codes.pdf" })
    ).toHaveCount(2, { timeout: 30_000 })

    await page.reload()
    // Titled after its first question, in the header and the list.
    await expect(
      page.getByRole("heading", {
        name: "What is the door code for the server room?",
      })
    ).toBeVisible()
    await expect(page.getByText("How often does it change?")).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Source 1: door-codes.pdf" })
    ).toHaveCount(2)
    await expect(
      page
        .getByRole("navigation", { name: "Conversations" })
        .getByRole("link", { name: /What is the door code/ })
    ).toHaveAttribute("aria-current", "page")

    // A new conversation starts empty, and the list opens the earlier one again.
    const list = page.getByRole("navigation", { name: "Conversations" })
    await list.getByRole("link", { name: "New conversation" }).click()
    await expect(page).toHaveURL(/\/ask$/)
    await expect(page.getByText("How often does it change?")).toHaveCount(0)
    await list.getByRole("link", { name: /What is the door code/ }).click()
    await expect(page.getByText("How often does it change?")).toBeVisible()
  })

  test("stopping an answer ends it and keeps nothing", async ({ browser }) => {
    const { page } = await adminOf(browser, "Raviga Capital")
    await setUpModelAndDocument(page)
    await page.getByRole("link", { name: "Ask", exact: true }).click()

    await ask(page, "What is the door code for the server room?")
    await expect(page.getByText("According to the documents:")).toBeVisible()
    await page.getByRole("button", { name: "Stop answering" }).click()

    await expect(
      page.getByText("Stopped. This answer isn't saved.")
    ).toBeVisible()
    await expect(page.getByRole("button", { name: "Ask" })).toBeVisible()
    await page.reload()
    await expect(
      page.getByText("Your conversations show up here.")
    ).toBeVisible()
  })
})

async function ask(page: Page, question: string) {
  await page.getByLabel("Your question").fill(question)
  await page.keyboard.press("Enter")
}

/** Points the workspace's model at the stand-in server and uploads a PDF it can answer from. */
async function setUpModelAndDocument(page: Page) {
  await page.goto("/settings")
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
  return code
}
