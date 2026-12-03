import { expect, type Page } from "@playwright/test"

import { pdf } from "./documents"

/**
 * The AI service's stand-in model server (ai-service/tests/fake_model.py), set up as a workspace's
 * Ollama server. For questions it answers from the first excerpt it was given, citing it as [1];
 * as the assistant it follows a fixed script of tool calls.
 */
export const FAKE_MODEL_URL =
  process.env.E2E_FAKE_MODEL_URL ?? "http://localhost:11435"

/** Points the workspace's model at the stand-in server. */
export async function chooseStandInModel(page: Page) {
  await page.goto("/settings")
  await page.getByRole("radio", { name: /Ollama/ }).check()
  await page.getByLabel("Model", { exact: true }).fill("stand-in")
  await page.getByLabel("Ollama server address").fill(FAKE_MODEL_URL)
  await page.getByRole("button", { name: "Save model" }).click()
  await expect(
    page.getByText("Saved. Questions now go to stand-in.")
  ).toBeVisible()
}

/** Uploads a one-page PDF and waits until it can be searched. */
export async function uploadPdf(page: Page, name: string, lines: string[]) {
  await page.getByRole("link", { name: "Documents", exact: true }).click()
  await page.getByLabel(/Drop files here/).setInputFiles({
    name,
    mimeType: "application/pdf",
    buffer: pdf(lines),
  })
  await expect(
    page
      .getByRole("row", { name: new RegExp(name.replace(".", "\\.")) })
      .getByText("Ready")
  ).toBeVisible({ timeout: 150_000 })
}
