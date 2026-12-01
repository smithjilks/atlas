import { expect, test } from "@playwright/test"

import { adminOf } from "./support/app"
import { corruptPdf, pdf } from "./support/documents"

/**
 * The whole ingestion pipeline: upload through the web app, core's outbox, Debezium, Kafka, the
 * worker (Docling), and the worker's status event back to core.
 */
test.describe("documents", () => {
  // The worker parses with Docling; the first document after it starts can take a while.
  test.setTimeout(180_000)

  test("an uploaded PDF becomes ready, and uploading it again keeps one copy", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Hooli Legal")
    const handbook = {
      name: "handbook.pdf",
      mimeType: "application/pdf",
      buffer: pdf([
        "Employee handbook",
        `Edition ${Date.now()}`,
        "Leave policy",
      ]),
    }

    await page.getByRole("link", { name: "Documents", exact: true }).click()
    await expect(page.getByText("No documents yet")).toBeVisible()
    await page.getByLabel(/Drop files here/).setInputFiles(handbook)
    await expect(page.getByText("handbook.pdf uploaded.")).toBeVisible()

    const row = page.getByRole("row", { name: /handbook\.pdf/ })
    await expect(row.getByText("Ready")).toBeVisible({ timeout: 150_000 })
    await expect(
      row.getByRole("cell", { name: "1", exact: true })
    ).toBeVisible()

    await page.getByLabel(/Drop files here/).setInputFiles(handbook)
    await expect(
      page.getByText("handbook.pdf is already in this workspace.")
    ).toBeVisible()
    await expect(page.getByRole("row", { name: /handbook\.pdf/ })).toHaveCount(
      1
    )
  })

  test("a corrupt file fails with a reason", async ({ browser }) => {
    const { page } = await adminOf(browser, "Initech Records")
    await page.goto("/documents")

    await page.getByLabel(/Drop files here/).setInputFiles({
      name: "scan.pdf",
      mimeType: "application/pdf",
      buffer: corruptPdf(),
    })

    const row = page.getByRole("row", { name: /scan\.pdf/ })
    await expect(row.getByText("Failed")).toBeVisible({ timeout: 150_000 })
    await expect(
      row.getByText("Atlas couldn't read this file.", { exact: false })
    ).toBeVisible()
    await page.getByRole("tab", { name: /Failed/ }).click()
    await expect(page.getByRole("tab", { name: /Failed/ })).toHaveAttribute(
      "aria-selected",
      "true"
    )
    await expect(page.getByRole("row", { name: /scan\.pdf/ })).toBeVisible()
    await page.getByRole("tab", { name: /Ready/ }).click()
    await expect(page.getByText("No documents with this status.")).toBeVisible()
  })

  test("files Atlas can't read are refused before upload", async ({
    browser,
  }) => {
    const { page } = await adminOf(browser, "Pied Piper")
    await page.goto("/documents")

    await page.getByLabel(/Drop files here/).setInputFiles({
      name: "notes.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("plain text"),
    })

    await expect(
      page.getByText("notes.txt: Atlas reads PDF, Word (.docx) and HTML files.")
    ).toBeVisible()
    await expect(page.getByText("No documents yet")).toBeVisible()
  })
})
